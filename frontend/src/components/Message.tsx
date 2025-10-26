/**
 * Individual message component with citation rendering
 */

import type { Message as MessageType } from "../types/chat";
import "./Message.css";

export interface MessageProps {
  message: MessageType;
}

export function Message({ message }: MessageProps) {
  const { role, content, citations, trace_url } = message;

  return (
    <div className={`message message--${role}`}>
      <div className="message__header">
        <span className="message__role">{role}</span>
        {trace_url && (
          <a
            href={trace_url}
            target="_blank"
            rel="noopener noreferrer"
            className="message__trace-link"
            aria-label="View trace in LangSmith"
          >
            View Trace
          </a>
        )}
      </div>
      <div className="message__content">{content}</div>
      {citations && citations.length > 0 && (
        <div className="message__citations">
          <strong>Sources:</strong>
          <ul>
            {citations.map((citation, index) => (
              <li key={citation.document_id || index}>
                {citation.uri ? (
                  <a
                    href={citation.uri}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    {citation.title || citation.uri}
                  </a>
                ) : (
                  <span>{citation.title || citation.document_id}</span>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
