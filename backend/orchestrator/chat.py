"""Chat orchestrator - coordinates LLM calls, memory, RAG, and tools."""

import json
import logging
import time
import uuid

import jsonschema
from langsmith.run_helpers import get_current_run_tree

from backend.app.api.schemas.chat import ChatResponse, Citation, TokenUsage
from backend.app.core.settings import get_settings
from backend.persistence import ConversationWindow, MemoryStore
from backend.observability import TracerClient, create_usage_metadata, traceable
from backend.providers.base import LLMProviderOptions
from backend.providers.factory import get_provider
from backend.rag import get_retriever
from backend.tools import get_registry

logger = logging.getLogger(__name__)

# Constants for tool execution
MAX_CONSECUTIVE_TOOL_FAILURES = 3  # Maximum consecutive failed tool iterations before breaking loop
TOOL_USE_PLACEHOLDER_MESSAGE = (
    "[Using tools to answer your question]"  # Placeholder for assistant tool use
)
EMPTY_RESPONSE_FALLBACK = (
    "I apologize, but I'm unable to provide a response at this time. Please try again."
)


@traceable(name="rag_retrieval", run_type="retriever")
async def _perform_rag_retrieval(query: str, user_id: str, settings):
    """Perform RAG retrieval with tracing.

    Args:
        query: User query for retrieval
        user_id: User identifier for filtering results
        settings: Application settings

    Returns:
        List of retrieved contexts or empty list on error
    """
    try:
        # Initialize RAG retriever
        try:
            retriever = get_retriever()
        except ValueError as e:
            logger.warning("RAG retrieval skipped: %s", str(e))
            return []

        # Retrieve relevant contexts
        contexts = await retriever.retrieve(query=query, user_id=user_id, use_mmr=True)

        # Add metadata to trace
        run_tree = get_current_run_tree()
        if run_tree:
            run_tree.extra = {
                **(run_tree.extra or {}),
                "top_k": settings.rag_top_k,
                "use_mmr": True,
                "num_results": len(contexts),
                "query_length": len(query),
            }

        return contexts

    except ValueError as e:
        # Expected errors (configuration, validation, etc.)
        logger.warning("RAG retrieval failed due to configuration: %s", str(e))
        return []
    except Exception as e:
        # Unexpected errors (infrastructure, network, etc.)
        logger.error("RAG retrieval failed unexpectedly: %s", str(e), exc_info=True)
        # Return empty list to allow request to continue gracefully
        return []


@traceable(name="tool_execution", run_type="tool")
async def _execute_tool(tool_name: str, tool_args: dict, registry):
    """Execute a single tool with tracing.

    Args:
        tool_name: Name of the tool to execute
        tool_args: Tool arguments
        registry: Tool registry

    Returns:
        Tuple of (results_text, tool_failed)
    """
    results_text = None
    tool_failed = False

    try:
        # Get tool from registry
        tool = registry.get(tool_name)
        if not tool:
            error_msg = f"Tool '{tool_name}' not found in registry"
            logger.error(error_msg)
            return f"Error: {error_msg}", True

        # Validate arguments against tool's input schema
        try:
            jsonschema.validate(instance=tool_args, schema=tool.input_schema)
        except jsonschema.ValidationError as ve:
            error_msg = f"Invalid arguments for tool '{tool_name}': {ve.message}"
            logger.error(error_msg)
            return f"Error: {error_msg}", True

        # Execute tool with validated arguments
        tool_result = await tool.execute(**tool_args)

        # Prepare tool response message (success or failure)
        if tool_result.success:
            logger.info(
                "Tool %s executed successfully: %d results",
                tool_name,
                len(tool_result.data.get("results", [])) if tool_result.data else 0,
            )

            # Use pre-formatted markdown from tool metadata if available
            if tool_result.metadata and "formatted_markdown" in tool_result.metadata:
                results_text = tool_result.metadata["formatted_markdown"]
            elif tool_result.data:
                # Fallback: convert data to simple string representation
                results_text = str(tool_result.data)
            else:
                results_text = "No results found."

            # Add metadata to trace
            run_tree = get_current_run_tree()
            if run_tree:
                run_tree.extra = {
                    **(run_tree.extra or {}),
                    "tool_name": tool_name,
                    "success": True,
                    "num_results": len(tool_result.data.get("results", []))
                    if tool_result.data
                    else 0,
                }
        else:
            error_msg = f"Tool execution failed: {tool_result.error}"
            logger.error("Tool %s failed: %s", tool_name, tool_result.error)
            results_text = error_msg
            tool_failed = True

            # Add error to trace
            run_tree = get_current_run_tree()
            if run_tree:
                run_tree.extra = {
                    **(run_tree.extra or {}),
                    "tool_name": tool_name,
                    "success": False,
                    "error": tool_result.error,
                }

    except json.JSONDecodeError as e:
        error_msg = f"Failed to parse tool arguments: {str(e)}"
        logger.error(error_msg)
        results_text = f"Error: {error_msg}"
        tool_failed = True
    except Exception as e:
        error_msg = f"Tool execution failed: {str(e)}"
        logger.error("Tool execution failed: %s", str(e), exc_info=True)
        results_text = f"Error: {error_msg}"
        tool_failed = True

    return results_text, tool_failed


async def _prepare_conversation_context(
    session_id: str,
    message: str,
    memory_store: MemoryStore,
    settings,
) -> list[dict]:
    """Prepare conversation history with windowing applied.

    Args:
        session_id: Session identifier
        message: Current user message
        memory_store: Memory store instance
        settings: Application settings

    Returns:
        Conversation history with current message appended
    """
    # Read short-term memory from session
    logger.debug("Reading conversation history for session: %s", session_id)
    await memory_store.get_or_create_session(session_id)
    messages = await memory_store.get_messages(session_id)

    # Apply conversation window
    window = ConversationWindow(
        max_tokens=settings.memory_max_tokens,
        max_turns=settings.memory_max_turns,
        model=settings.llm_model,
        system_prompt="You are a helpful AI assistant.",
    )
    conversation_history = window.apply_window(messages)

    logger.debug("Conversation window: %d messages in context", len(conversation_history))

    # Add current user message to conversation
    conversation_history.append({"role": "user", "content": message})

    return conversation_history


async def _inject_rag_context(
    conversation_history: list[dict],
    query: str,
    user_id: str,
    settings,
) -> tuple[list[dict], list[Citation]]:
    """Perform RAG retrieval and inject into conversation.

    Args:
        conversation_history: Current conversation history
        query: User query for retrieval
        user_id: User identifier for filtering results
        settings: Application settings

    Returns:
        Tuple of (updated conversation history, citations)
    """
    citations = []
    contexts = await _perform_rag_retrieval(query, user_id, settings)

    if contexts:
        logger.debug("Retrieved %d contexts from RAG", len(contexts))

        # Initialize retriever to format contexts and get citations
        try:
            retriever = get_retriever()
            # Format contexts for prompt
            context_text = retriever.format_contexts_for_prompt(
                contexts, include_citations=True
            )

            # Inject RAG context into conversation
            rag_system_msg = f"""You have access to the following relevant information from the knowledge base:

{context_text}

Use this information to answer the user's question accurately. If the information is relevant, cite your sources. If the knowledge base doesn't contain relevant information, say so and answer based on your general knowledge."""

            conversation_history.insert(-1, {"role": "system", "content": rag_system_msg})

            # Collect citations
            citations = [
                Citation(
                    document_id=ctx["document_id"],
                    title=ctx["title"],
                    uri=ctx["uri"],
                )
                for ctx in retriever.get_unique_sources(contexts)
            ]
        except ValueError as e:
            logger.warning("Could not initialize retriever for formatting contexts: %s", str(e))

    return conversation_history, citations


def _prepare_tools_and_options(
    enable_tools: bool,
    stream: bool,
    temperature: float | None,
    max_tokens: int | None,
    settings,
) -> tuple[list | None, str | None, LLMProviderOptions]:
    """Prepare tool definitions and provider options.

    Args:
        enable_tools: Whether tools are enabled
        stream: Whether streaming is enabled
        temperature: Temperature override
        max_tokens: Max tokens override
        settings: Application settings

    Returns:
        Tuple of (tools list, tool_choice, provider options)
    """
    tools = None
    tool_choice = None

    # Tool execution is not supported in streaming mode
    if stream and enable_tools:
        logger.warning(
            "Tool execution is not supported in streaming mode. "
            "Tools have been disabled for this request. "
            "Consider using non-streaming mode for tool-enabled requests."
        )
        enable_tools = False

    if enable_tools and settings.tools_enabled and settings.web_search_enabled:
        logger.debug("Preparing tools for request")
        try:
            # Get tool definitions from already-initialized registry
            registry = get_registry()
            tools = registry.to_openai_functions()

            if tools:
                logger.debug("Prepared %d tools for LLM", len(tools))
                # Let the model decide whether to use tools
                tool_choice = "auto"

        except Exception as e:
            logger.error("Tool preparation failed: %s", str(e))
            # Continue without tools on error
            tools = None

    # Build provider options
    provider_options = LLMProviderOptions(
        model=settings.llm_model,
        temperature=temperature if temperature is not None else settings.llm_temperature,
        max_tokens=max_tokens if max_tokens is not None else settings.llm_max_tokens,
        timeout=settings.llm_timeout,
        stream=stream,
        tools=tools,
        tool_choice=tool_choice,
    )

    return tools, tool_choice, provider_options


async def _execute_tool_iteration_loop(
    llm_response,
    conversation_history: list[dict],
    tools: list | None,
    tool_choice: str | None,
    provider,
    provider_options: LLMProviderOptions,
    max_tool_iterations: int,
    llm_start_time: float,
) -> tuple[any, list[dict], list[dict], float]:
    """Execute tool calls in iteration loop until completion.

    Args:
        llm_response: Initial LLM response
        conversation_history: Current conversation history
        tools: Available tools
        tool_choice: Tool choice strategy
        provider: LLM provider instance
        provider_options: Provider options
        max_tool_iterations: Maximum iterations
        llm_start_time: Start time for latency tracking

    Returns:
        Tuple of (final response, updated conversation history, tool messages, latency)
    """
    tool_iteration = 0
    consecutive_failures = 0
    max_consecutive_failures = MAX_CONSECUTIVE_TOOL_FAILURES
    tool_messages_for_memory = []

    while (
        llm_response.tool_calls
        and tools
        and tool_iteration < max_tool_iterations
        and consecutive_failures < max_consecutive_failures
    ):
        tool_iteration += 1
        logger.info(
            "LLM requested %d tool calls (iteration %d/%d)",
            len(llm_response.tool_calls),
            tool_iteration,
            max_tool_iterations,
        )

        registry = get_registry()
        iteration_has_failure = False

        # Add assistant message with tool calls ONCE per iteration
        conversation_history.append(
            {
                "role": "assistant",
                "content": None,
                "tool_calls": llm_response.tool_calls,
            }
        )

        for tool_call in llm_response.tool_calls:
            tool_name = tool_call["function"]["name"]
            tool_args_json = tool_call["function"]["arguments"]

            logger.debug("Executing tool: %s with args: %s", tool_name, tool_args_json)

            results_text = None
            tool_failed = False
            try:
                # Parse arguments
                tool_args = json.loads(tool_args_json)

                # Execute tool with tracing
                results_text, tool_failed = await _execute_tool(tool_name, tool_args, registry)

            except json.JSONDecodeError as e:
                error_msg = f"Failed to parse tool arguments: {str(e)}"
                logger.error(error_msg)
                results_text = f"Error: {error_msg}"
                tool_failed = True
            except Exception as e:
                error_msg = f"Tool execution failed: {str(e)}"
                logger.error("Tool execution failed: %s", str(e), exc_info=True)
                results_text = f"Error: {error_msg}"
                tool_failed = True

            # Track if this iteration had any failures
            if tool_failed:
                iteration_has_failure = True

            # Append tool result to conversation for follow-up LLM call
            if results_text:
                conversation_history.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_call["id"],
                        "content": results_text,
                    }
                )
                # Track for memory persistence
                tool_messages_for_memory.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_call["id"],
                        "content": results_text,
                        "tool_name": tool_name,
                    }
                )

        # Update consecutive failure counter
        if iteration_has_failure:
            consecutive_failures += 1
            logger.warning(
                "Tool iteration %d had failures (consecutive: %d/%d)",
                tool_iteration,
                consecutive_failures,
                max_consecutive_failures,
            )
        else:
            consecutive_failures = 0  # Reset on success

        # Make follow-up LLM call with tool results
        follow_up_tools = tools if tool_iteration < max_tool_iterations else None
        follow_up_tool_choice = tool_choice if tool_iteration < max_tool_iterations else None

        if follow_up_tools is None:
            logger.info("Disabling tools for follow-up call (iteration limit reached)")

        second_call_options = LLMProviderOptions(
            model=provider_options.model,
            temperature=provider_options.temperature,
            max_tokens=provider_options.max_tokens,
            timeout=provider_options.timeout,
            stream=provider_options.stream,
            tools=follow_up_tools,
            tool_choice=follow_up_tool_choice,
        )

        # Convert conversation history to prompt string for provider
        prompt_str = "\n".join(
            [
                f"{msg['role']}: {msg.get('content', '')}"
                for msg in conversation_history
                if msg.get("content")
            ]
        )
        llm_response = await provider.generate(prompt_str, second_call_options)

    llm_latency_ms = (time.perf_counter() - llm_start_time) * 1000

    return llm_response, conversation_history, tool_messages_for_memory, llm_latency_ms


async def _persist_to_memory(
    session_id: str,
    user_message: str,
    assistant_content: str,
    tool_messages: list[dict],
    memory_store: MemoryStore,
    settings,
    llm_model: str,
    finish_reason: str | None = None,
    token_count: int | None = None,
) -> None:
    """Save conversation messages to memory store.

    Args:
        session_id: Session identifier
        user_message: User's message
        assistant_content: Assistant's response
        tool_messages: List of tool call messages
        memory_store: Memory store instance
        settings: Application settings
        llm_model: Model used for response
        finish_reason: LLM finish reason
        token_count: Token count for response
    """
    logger.debug("Writing messages to memory for session: %s", session_id)

    # Store user message
    await memory_store.add_message(
        session_id=session_id,
        role="user",
        content=user_message,
        model=settings.llm_model,
    )

    # Store tool call results if any tools were executed
    if tool_messages:
        logger.debug("Storing %d tool call results to memory", len(tool_messages))

        # Store assistant message indicating tool use
        await memory_store.add_message(
            session_id=session_id,
            role="assistant",
            content=TOOL_USE_PLACEHOLDER_MESSAGE,
            model=llm_model,
        )

        # Then store each tool result
        for tool_msg in tool_messages:
            await memory_store.add_message(
                session_id=session_id,
                role="tool",
                content=tool_msg["content"],
                model=settings.llm_model,
            )

    # Store assistant response
    await memory_store.add_message(
        session_id=session_id,
        role="assistant",
        content=assistant_content,
        model=llm_model,
        finish_reason=finish_reason,
        token_count=token_count,
    )


@traceable(name="chat_request", run_type="chain")
async def process_chat_request(
    message: str,
    session_id: str | None = None,
    enable_rag: bool = False,
    enable_tools: bool = False,
    temperature: float | None = None,
    max_tokens: int | None = None,
    stream: bool = False,
) -> ChatResponse:
    """Process a chat request through the orchestration pipeline.

    This function orchestrates the complete chat flow:
    1. Prepares conversation context from memory
    2. Injects RAG context if enabled
    3. Calls LLM provider with optional tools
    4. Executes tool calls in iteration loop
    5. Persists conversation to memory
    6. Returns structured response

    Args:
        message: User's input message
        session_id: Optional session identifier for context
        enable_rag: Whether to use RAG retrieval
        enable_tools: Whether to enable tool usage
        temperature: LLM temperature override
        max_tokens: Maximum tokens for response
        stream: Whether to stream the response

    Returns:
        ChatResponse with generated content and metadata

    Raises:
        ProviderError: If LLM provider encounters an error

    Note:
        Tool execution is currently only supported in non-streaming mode.
        If stream=True and enable_tools=True, tools will be disabled automatically.
    """
    settings = get_settings()
    start_time = time.perf_counter()

    # Generate session ID if not provided
    if not session_id:
        session_id = str(uuid.uuid4())

    # Log request details
    logger.info(
        "Processing chat request: session_id=%s, rag=%s, tools=%s",
        session_id,
        enable_rag,
        enable_tools,
    )

    # Initialize memory store
    memory_store = MemoryStore()

    # Step 1: Prepare conversation context from memory
    conversation_history = await _prepare_conversation_context(
        session_id, message, memory_store, settings
    )

    # Step 2: Perform RAG retrieval if enabled
    citations = []
    if enable_rag and settings.rag_enabled:
        logger.debug("Performing RAG retrieval for query")
        # Use default test user_id for RAG filtering
        # TODO: Extract user_id from authenticated session when auth is implemented
        test_user_id = "00000000-0000-0000-0000-000000000000"
        conversation_history, citations = await _inject_rag_context(
            conversation_history, message, test_user_id, settings
        )

    # Step 3: Prepare tools and provider options
    tools, tool_choice, provider_options = _prepare_tools_and_options(
        enable_tools, stream, temperature, max_tokens, settings
    )

    # Step 4: Validate API key and get provider
    api_key = settings.openai_api_key.get_secret_value() if settings.openai_api_key else None
    if not api_key:
        logger.error("LLM provider API key not configured")
        raise ValueError("LLM provider API key not configured. Please check environment variables.")

    provider_config = {
        "api_key": api_key,
        "model": settings.llm_model,
        "temperature": settings.llm_temperature,
        "timeout": settings.llm_timeout,
        "max_retries": settings.llm_max_retries,
    }

    provider = get_provider(settings.llm_provider, provider_config)
    logger.debug("Calling provider: %s with model: %s", provider.name, provider_options.model)

    # Step 5: Make initial LLM call
    llm_start_time = time.perf_counter()

    # Convert conversation to prompt string for provider
    prompt_str = "\n".join([f"{msg['role']}: {msg['content']}" for msg in conversation_history])
    llm_response = await provider.generate(prompt_str, provider_options)

    # Step 6: Execute tool iteration loop if tools were requested
    tool_messages_for_memory = []
    if llm_response.tool_calls and tools:
        llm_response, conversation_history, tool_messages_for_memory, llm_latency_ms = (
            await _execute_tool_iteration_loop(
                llm_response,
                conversation_history,
                tools,
                tool_choice,
                provider,
                provider_options,
                settings.tools_max_iterations,
                llm_start_time,
            )
        )
    else:
        llm_latency_ms = (time.perf_counter() - llm_start_time) * 1000

    # Ensure we have content in the response
    if not llm_response.content or llm_response.content.strip() == "":
        logger.warning("LLM response has empty content, using fallback")
        llm_response.content = EMPTY_RESPONSE_FALLBACK

    # Calculate total orchestration latency
    total_latency_ms = (time.perf_counter() - start_time) * 1000

    logger.debug(
        "LLM call latency: %.2fms, Total orchestration latency: %.2fms",
        llm_latency_ms,
        total_latency_ms,
    )

    # Step 7: Persist conversation to memory
    await _persist_to_memory(
        session_id=session_id,
        user_message=message,
        assistant_content=llm_response.content,
        tool_messages=tool_messages_for_memory,
        memory_store=memory_store,
        settings=settings,
        llm_model=llm_response.model,
        finish_reason=llm_response.finish_reason,
        token_count=llm_response.usage.completion_tokens if llm_response.usage else None,
    )

    # Step 8: Add trace metadata and build response
    trace_url = None
    if TracerClient.is_enabled():
        try:
            run_tree = get_current_run_tree()
            if run_tree and run_tree.id:
                trace_url = TracerClient.create_trace_url(str(run_tree.id))

            if run_tree:
                # Add usage and cost metadata
                if llm_response.usage:
                    metadata = create_usage_metadata(
                        prompt_tokens=llm_response.usage.prompt_tokens,
                        completion_tokens=llm_response.usage.completion_tokens,
                        total_tokens=llm_response.usage.total_tokens,
                        model=llm_response.model,
                        provider=llm_response.provider or "openai",
                        latency_ms=llm_latency_ms,
                    )
                    run_tree.extra = {**(run_tree.extra or {}), **metadata}

                # Add flags and configuration
                run_tree.tags = run_tree.tags or []
                if enable_rag:
                    run_tree.tags.append("rag_enabled")
                if enable_tools:
                    run_tree.tags.append("tools_enabled")
                run_tree.tags.append(f"model:{llm_response.model}")
                run_tree.tags.append(f"provider:{llm_response.provider or 'openai'}")

        except Exception as e:
            logger.warning("Failed to attach trace metadata: %s", str(e))

    # Build response
    usage = None
    if llm_response.usage:
        usage = TokenUsage(
            prompt_tokens=llm_response.usage.prompt_tokens,
            completion_tokens=llm_response.usage.completion_tokens,
            total_tokens=llm_response.usage.total_tokens,
        )

    logger.info(
        "Chat request completed: llm_latency=%.2fms, total_latency=%.2fms, tokens=%s, trace_url=%s",
        llm_latency_ms,
        total_latency_ms,
        usage.total_tokens if usage else "unknown",
        trace_url or "none",
    )

    return ChatResponse(
        message=llm_response.content,
        session_id=session_id,
        model=llm_response.model,
        finish_reason=llm_response.finish_reason,
        usage=usage,
        latency_ms=llm_latency_ms,
        provider=llm_response.provider,
        citations=citations if citations else None,
        trace_url=trace_url,
    )
