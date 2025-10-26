/**
 * Chat input component with send button and character count
 */

import { useState, FormEvent, KeyboardEvent } from "react";
import "./ChatInput.css";

export interface ChatInputProps {
  onSend: (message: string) => void;
  disabled?: boolean;
  placeholder?: string;
  maxLength?: number;
}

export function ChatInput({
  onSend,
  disabled = false,
  placeholder = "Type your message...",
  maxLength = 32000,
}: ChatInputProps) {
  const [value, setValue] = useState("");

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (value.trim() && !disabled) {
      onSend(value);
      setValue("");
    }
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    // Submit on Ctrl+Enter or Cmd+Enter
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      handleSubmit(e as unknown as FormEvent);
    }
  };

  const isOverLimit = value.length > maxLength;
  const canSend = value.trim() && !disabled && !isOverLimit;

  return (
    <form className="chat-input" onSubmit={handleSubmit}>
      <div className="chat-input__wrapper">
        <textarea
          className="chat-input__textarea"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={placeholder}
          disabled={disabled}
          rows={3}
          aria-label="Message input"
          aria-describedby="char-count"
        />
        <div className="chat-input__footer">
          <span
            id="char-count"
            className={`chat-input__count ${isOverLimit ? "chat-input__count--over" : ""}`}
          >
            {value.length} / {maxLength}
          </span>
          <button
            type="submit"
            className="chat-input__button"
            disabled={!canSend}
            aria-label="Send message"
          >
            Send
          </button>
        </div>
      </div>
      <p className="chat-input__hint">
        Tip: Press <kbd>Ctrl+Enter</kbd> or <kbd>Cmd+Enter</kbd> to send
      </p>
    </form>
  );
}
