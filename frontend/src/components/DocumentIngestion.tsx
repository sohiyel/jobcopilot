/**
 * Document ingestion component for RAG
 */

import { useState } from "react";
import { ingestText, ingestUrl, APIError } from "../lib/api";
import "./DocumentIngestion.css";

export interface DocumentIngestionProps {
  disabled?: boolean;
}

export function DocumentIngestion({ disabled = false }: DocumentIngestionProps) {
  const [activeTab, setActiveTab] = useState<"text" | "url">("text");
  const [text, setText] = useState("");
  const [title, setTitle] = useState("");
  const [url, setUrl] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [message, setMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);

  const handleIngestText = async () => {
    if (!text.trim()) {
      setMessage({ type: "error", text: "Please enter some text to ingest" });
      return;
    }

    setIsLoading(true);
    setMessage(null);

    try {
      const response = await ingestText({
        text: text.trim(),
        title: title.trim() || undefined,
      });

      setMessage({
        type: "success",
        text: `Successfully ingested "${response.title || "Untitled"}" with ${response.chunks_created} chunks`,
      });
      setText("");
      setTitle("");
    } catch (error) {
      const errorMessage = error instanceof APIError ? error.message : "Failed to ingest text";
      setMessage({ type: "error", text: errorMessage });
    } finally {
      setIsLoading(false);
    }
  };

  const handleIngestUrl = async () => {
    if (!url.trim()) {
      setMessage({ type: "error", text: "Please enter a URL to ingest" });
      return;
    }

    setIsLoading(true);
    setMessage(null);

    try {
      const response = await ingestUrl({
        url: url.trim(),
      });

      setMessage({
        type: "success",
        text: `Successfully ingested "${response.title || url}" with ${response.chunks_created} chunks`,
      });
      setUrl("");
    } catch (error) {
      const errorMessage = error instanceof APIError ? error.message : "Failed to ingest URL";
      setMessage({ type: "error", text: errorMessage });
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="document-ingestion">
      <h3 className="document-ingestion__title">Add Documents</h3>

      <div className="document-ingestion__tabs">
        <button
          className={`document-ingestion__tab ${activeTab === "text" ? "document-ingestion__tab--active" : ""}`}
          onClick={() => setActiveTab("text")}
          disabled={disabled || isLoading}
        >
          Text
        </button>
        <button
          className={`document-ingestion__tab ${activeTab === "url" ? "document-ingestion__tab--active" : ""}`}
          onClick={() => setActiveTab("url")}
          disabled={disabled || isLoading}
        >
          URL
        </button>
      </div>

      {message && (
        <div className={`document-ingestion__message document-ingestion__message--${message.type}`}>
          {message.text}
        </div>
      )}

      {activeTab === "text" && (
        <div className="document-ingestion__form">
          <input
            type="text"
            className="document-ingestion__input"
            placeholder="Title (optional)"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            disabled={disabled || isLoading}
          />
          <textarea
            className="document-ingestion__textarea"
            placeholder="Paste your text here..."
            value={text}
            onChange={(e) => setText(e.target.value)}
            disabled={disabled || isLoading}
            rows={8}
          />
          <button
            className="document-ingestion__button"
            onClick={handleIngestText}
            disabled={disabled || isLoading || !text.trim()}
          >
            {isLoading ? "Ingesting..." : "Add Text"}
          </button>
        </div>
      )}

      {activeTab === "url" && (
        <div className="document-ingestion__form">
          <input
            type="url"
            className="document-ingestion__input"
            placeholder="https://example.com/article"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            disabled={disabled || isLoading}
          />
          <button
            className="document-ingestion__button"
            onClick={handleIngestUrl}
            disabled={disabled || isLoading || !url.trim()}
          >
            {isLoading ? "Ingesting..." : "Add URL"}
          </button>
        </div>
      )}
    </div>
  );
}
