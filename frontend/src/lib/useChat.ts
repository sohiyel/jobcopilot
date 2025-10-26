/**
 * Custom hook for managing chat state and interactions
 */

import { useState, useCallback } from "react";
import { sendChatMessage, APIError } from "./api";
import type { Message, ChatRequest } from "../types/chat";

export interface ChatSettings {
  enableRag: boolean;
  enableTools: boolean;
  temperature?: number;
  maxTokens?: number;
}

export interface UseChatReturn {
  messages: Message[];
  isLoading: boolean;
  error: string | null;
  sessionId: string | null;
  settings: ChatSettings;
  sendMessage: (content: string) => Promise<void>;
  updateSettings: (settings: Partial<ChatSettings>) => void;
  clearError: () => void;
}

const DEFAULT_SETTINGS: ChatSettings = {
  enableRag: false,
  enableTools: false,
};

export function useChat(initialSessionId?: string): UseChatReturn {
  const [messages, setMessages] = useState<Message[]>([
    {
      role: "assistant",
      content: "Hello! How can I assist you today?",
      timestamp: new Date(),
    },
  ]);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sessionId, setSessionId] = useState<string | null>(
    initialSessionId || null
  );
  const [settings, setSettings] = useState<ChatSettings>(DEFAULT_SETTINGS);

  const sendMessage = useCallback(
    async (content: string) => {
      if (!content.trim()) return;

      // Add user message to UI immediately
      const userMessage: Message = {
        role: "user",
        content: content.trim(),
        timestamp: new Date(),
      };
      setMessages((prev) => [...prev, userMessage]);
      setIsLoading(true);
      setError(null);

      try {
        const request: ChatRequest = {
          message: content.trim(),
          session_id: sessionId || undefined,
          enable_rag: settings.enableRag,
          enable_tools: settings.enableTools,
          temperature: settings.temperature,
          max_tokens: settings.maxTokens,
          stream: false, // Streaming not yet supported per PRD
        };

        const response = await sendChatMessage(request);

        // Update session ID if this is the first message
        if (!sessionId && response.session_id) {
          setSessionId(response.session_id);
        }

        // Add assistant message to UI
        const assistantMessage: Message = {
          role: "assistant",
          content: response.message,
          citations: response.citations,
          trace_url: response.trace_url,
          timestamp: new Date(),
        };
        setMessages((prev) => [...prev, assistantMessage]);
      } catch (err) {
        const errorMessage =
          err instanceof APIError
            ? err.message
            : "An unexpected error occurred. Please try again.";
        setError(errorMessage);

        // Add error message to chat
        const errorMsg: Message = {
          role: "assistant",
          content: `Error: ${errorMessage}`,
          timestamp: new Date(),
        };
        setMessages((prev) => [...prev, errorMsg]);
      } finally {
        setIsLoading(false);
      }
    },
    [sessionId, settings]
  );

  const updateSettings = useCallback((newSettings: Partial<ChatSettings>) => {
    setSettings((prev) => ({ ...prev, ...newSettings }));
  }, []);

  const clearError = useCallback(() => {
    setError(null);
  }, []);

  return {
    messages,
    isLoading,
    error,
    sessionId,
    settings,
    sendMessage,
    updateSettings,
    clearError,
  };
}
