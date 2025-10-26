/**
 * Tests for useChat hook
 */

import { renderHook, act, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { useChat } from "./useChat";
import { APIError } from "./api";
import * as api from "./api";
import type { ChatResponse } from "../types/chat";

// Mock only the API functions, not the entire module
vi.mock("./api", async () => {
  const actual = await vi.importActual<typeof api>("./api");
  return {
    ...actual,
    sendChatMessage: vi.fn(),
    ingestText: vi.fn(),
    ingestUrl: vi.fn(),
  };
});

describe("useChat", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("initializes with default state", () => {
    const { result } = renderHook(() => useChat());

    expect(result.current.messages).toHaveLength(1);
    expect(result.current.messages[0].role).toBe("assistant");
    expect(result.current.messages[0].content).toBe("Hello! How can I assist you today?");
    expect(result.current.isLoading).toBe(false);
    expect(result.current.error).toBeNull();
    expect(result.current.sessionId).toBeNull();
    expect(result.current.settings).toEqual({
      enableRag: false,
      enableTools: false,
    });
  });

  it("initializes with provided session ID", () => {
    const testSessionId = "test-session-123";
    const { result } = renderHook(() => useChat(testSessionId));

    expect(result.current.sessionId).toBe(testSessionId);
  });

  it("sends a message successfully", async () => {
    const mockResponse: ChatResponse = {
      message: "This is a test response",
      session_id: "new-session-id",
      model: "gpt-4o-mini",
      citations: [],
      trace_url: undefined,
    };

    vi.mocked(api.sendChatMessage).mockResolvedValueOnce(mockResponse);

    const { result } = renderHook(() => useChat());

    await act(async () => {
      await result.current.sendMessage("Hello");
    });

    await waitFor(() => {
      expect(result.current.isLoading).toBe(false);
    });

    // Should have 3 messages: initial assistant, user, and response
    expect(result.current.messages).toHaveLength(3);
    expect(result.current.messages[1].role).toBe("user");
    expect(result.current.messages[1].content).toBe("Hello");
    expect(result.current.messages[2].role).toBe("assistant");
    expect(result.current.messages[2].content).toBe("This is a test response");
    expect(result.current.sessionId).toBe("new-session-id");
  });

  it("does not send empty messages", async () => {
    const { result } = renderHook(() => useChat());

    await act(async () => {
      await result.current.sendMessage("   ");
    });

    expect(api.sendChatMessage).not.toHaveBeenCalled();
    expect(result.current.messages).toHaveLength(1); // Only initial message
  });

  it("handles API errors gracefully", async () => {
    const mockError = new APIError("Network error", 500);
    vi.mocked(api.sendChatMessage).mockRejectedValueOnce(mockError);

    const { result } = renderHook(() => useChat());

    await act(async () => {
      await result.current.sendMessage("Test message");
    });

    await waitFor(() => {
      expect(result.current.isLoading).toBe(false);
    });

    expect(result.current.error).toBe("Network error");
    // Should have user message and error message
    expect(result.current.messages).toHaveLength(3);
    expect(result.current.messages[2].content).toContain("Error: Network error");
  });

  it("handles unknown errors gracefully", async () => {
    const mockError = new Error("Unknown error");
    vi.mocked(api.sendChatMessage).mockRejectedValueOnce(mockError);

    const { result } = renderHook(() => useChat());

    await act(async () => {
      await result.current.sendMessage("Test message");
    });

    await waitFor(() => {
      expect(result.current.isLoading).toBe(false);
    });

    expect(result.current.error).toBe("An unexpected error occurred. Please try again.");
  });

  it("updates settings correctly", () => {
    const { result } = renderHook(() => useChat());

    act(() => {
      result.current.updateSettings({ enableRag: true });
    });

    expect(result.current.settings.enableRag).toBe(true);
    expect(result.current.settings.enableTools).toBe(false);

    act(() => {
      result.current.updateSettings({ enableTools: true, temperature: 0.7 });
    });

    expect(result.current.settings.enableRag).toBe(true);
    expect(result.current.settings.enableTools).toBe(true);
    expect(result.current.settings.temperature).toBe(0.7);
  });

  it("sends correct settings with message", async () => {
    const mockResponse: ChatResponse = {
      message: "Response",
      session_id: "session-id",
      model: "gpt-4o-mini",
      citations: [],
      trace_url: undefined,
    };

    vi.mocked(api.sendChatMessage).mockResolvedValueOnce(mockResponse);

    const { result } = renderHook(() => useChat());

    act(() => {
      result.current.updateSettings({
        enableRag: true,
        enableTools: true,
        temperature: 0.8,
        maxTokens: 1000,
      });
    });

    await act(async () => {
      await result.current.sendMessage("Test");
    });

    expect(api.sendChatMessage).toHaveBeenCalledWith(
      expect.objectContaining({
        message: "Test",
        enable_rag: true,
        enable_tools: true,
        temperature: 0.8,
        max_tokens: 1000,
        stream: false,
      })
    );
  });

  it("preserves session ID across multiple messages", async () => {
    const firstResponse: ChatResponse = {
      message: "First response",
      session_id: "session-123",
      model: "gpt-4o-mini",
      citations: [],
      trace_url: undefined,
    };

    const secondResponse: ChatResponse = {
      message: "Second response",
      session_id: "session-123",
      model: "gpt-4o-mini",
      citations: [],
      trace_url: undefined,
    };

    vi.mocked(api.sendChatMessage)
      .mockResolvedValueOnce(firstResponse)
      .mockResolvedValueOnce(secondResponse);

    const { result } = renderHook(() => useChat());

    await act(async () => {
      await result.current.sendMessage("First message");
    });

    await waitFor(() => {
      expect(result.current.sessionId).toBe("session-123");
    });

    await act(async () => {
      await result.current.sendMessage("Second message");
    });

    // Verify second call includes session_id
    expect(api.sendChatMessage).toHaveBeenLastCalledWith(
      expect.objectContaining({
        session_id: "session-123",
      })
    );
  });

  it("includes citations in assistant messages", async () => {
    const mockCitations = [
      {
        document_id: "doc-1",
        title: "Test Document",
        uri: "https://example.com/doc1",
      },
    ];

    const mockResponse: ChatResponse = {
      message: "Response with citations",
      session_id: "session-id",
      model: "gpt-4o-mini",
      citations: mockCitations,
      trace_url: "https://trace.url",
    };

    vi.mocked(api.sendChatMessage).mockResolvedValueOnce(mockResponse);

    const { result } = renderHook(() => useChat());

    await act(async () => {
      await result.current.sendMessage("Test");
    });

    await waitFor(() => {
      expect(result.current.messages).toHaveLength(3);
    });

    const assistantMessage = result.current.messages[2];
    expect(assistantMessage.citations).toEqual(mockCitations);
    expect(assistantMessage.trace_url).toBe("https://trace.url");
  });

  it("clears error when clearError is called", async () => {
    const mockError = new APIError("Test error");
    vi.mocked(api.sendChatMessage).mockRejectedValueOnce(mockError);

    const { result } = renderHook(() => useChat());

    await act(async () => {
      await result.current.sendMessage("Test");
    });

    // Wait for error to be set
    await waitFor(() => {
      expect(result.current.isLoading).toBe(false);
    });

    expect(result.current.error).toBe("Test error");

    act(() => {
      result.current.clearError();
    });

    expect(result.current.error).toBeNull();
  });

  it("sets loading state during message sending", async () => {
    let resolvePromise: (value: ChatResponse) => void;
    const promise = new Promise<ChatResponse>((resolve) => {
      resolvePromise = resolve;
    });

    vi.mocked(api.sendChatMessage).mockReturnValue(promise);

    const { result } = renderHook(() => useChat());

    act(() => {
      result.current.sendMessage("Test");
    });

    // Should be loading immediately
    expect(result.current.isLoading).toBe(true);

    await act(async () => {
      resolvePromise!({
        message: "Response",
        session_id: "session-id",
        model: "gpt-4o-mini",
        citations: [],
        trace_url: undefined,
      });
      await promise;
    });

    // Should not be loading after completion
    expect(result.current.isLoading).toBe(false);
  });
});
