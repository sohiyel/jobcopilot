/**
 * Message list component displaying conversation history
 */

import { useEffect, useRef } from "react";
import { Message } from "./Message";
import type { Message as MessageType } from "../types/chat";
import "./MessageList.css";

export interface MessageListProps {
  messages: MessageType[];
  isLoading?: boolean;
}

export function MessageList({ messages, isLoading = false }: MessageListProps) {
  const messagesEndRef = useRef<HTMLDivElement>(null);

  // Auto-scroll to bottom when new messages arrive
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  return (
    <div className="message-list" role="log" aria-live="polite">
      {messages.length === 0 ? (
        <div className="message-list__empty">
          No messages yet. Start a conversation!
        </div>
      ) : (
        messages.map((message, index) => (
          <Message key={index} message={message} />
        ))
      )}
      {isLoading && (
        <div className="message-list__loading" aria-label="Loading response">
          <span className="loading-dot"></span>
          <span className="loading-dot"></span>
          <span className="loading-dot"></span>
        </div>
      )}
      <div ref={messagesEndRef} />
    </div>
  );
}
