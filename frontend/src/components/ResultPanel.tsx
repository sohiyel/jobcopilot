import { useState } from "react";
import { supabase } from "../lib/supabase";
import { config } from "../lib/config";
import { Toast } from "./Toast";
import "./ResultPanel.css";

interface Generation {
  generation_id: string;
  job_title: string | null;
  output_text: string;
  created_at: string;
}

interface ResultPanelProps {
  generation: Generation | null;
}

export function ResultPanel({ generation }: ResultPanelProps) {
  const [copySuccess, setCopySuccess] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [downloadingTxt, setDownloadingTxt] = useState(false);
  const [downloadingPdf, setDownloadingPdf] = useState(false);

  const handleCopy = async () => {
    if (!generation?.output_text) return;

    try {
      await navigator.clipboard.writeText(generation.output_text);
      setCopySuccess(true);
      setTimeout(() => setCopySuccess(false), 2000);
    } catch (err) {
      console.error("Failed to copy:", err);
      setError("Failed to copy to clipboard. Please try again.");
    }
  };

  const handleDownloadTxt = async () => {
    if (!generation || downloadingTxt) return;

    setDownloadingTxt(true);
    setError(null);

    try {
      const {
        data: { session },
      } = await supabase.auth.getSession();
      if (!session) {
        setError("Not authenticated. Please sign in again.");
        return;
      }

      const response = await fetch(
        `${config.apiBaseUrl}/api/generations/${generation.generation_id}/txt`,
        {
          headers: {
            Authorization: `Bearer ${session.access_token}`,
          },
        }
      );

      if (!response.ok) {
        const errorText = await response.text();
        throw new Error(errorText || "Download failed");
      }

      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `motivation-letter-${generation.generation_id}.txt`;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch (err) {
      console.error("Failed to download TXT:", err);
      setError(
        err instanceof Error ? err.message : "Failed to download TXT file. Please try again."
      );
    } finally {
      setDownloadingTxt(false);
    }
  };

  const handleDownloadPdf = async () => {
    if (!generation || downloadingPdf) return;

    setDownloadingPdf(true);
    setError(null);

    try {
      const {
        data: { session },
      } = await supabase.auth.getSession();
      if (!session) {
        setError("Not authenticated. Please sign in again.");
        return;
      }

      const response = await fetch(
        `${config.apiBaseUrl}/api/generations/${generation.generation_id}/pdf`,
        {
          headers: {
            Authorization: `Bearer ${session.access_token}`,
          },
        }
      );

      if (!response.ok) {
        const errorText = await response.text();
        throw new Error(errorText || "Download failed");
      }

      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `motivation-letter-${generation.generation_id}.pdf`;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch (err) {
      console.error("Failed to download PDF:", err);
      setError(
        err instanceof Error ? err.message : "Failed to download PDF file. Please try again."
      );
    } finally {
      setDownloadingPdf(false);
    }
  };

  if (!generation) {
    return (
      <div className="result-panel result-panel--empty">
        <div className="result-empty">
          <div className="result-empty__icon">📝</div>
          <h3>No letter generated yet</h3>
          <p>Upload your documents and fill in the job details to get started</p>
        </div>
      </div>
    );
  }

  return (
    <div className="result-panel">
      <div className="result-header">
        <div>
          <h2 className="result-header__title">Your Motivation Letter</h2>
          {generation.job_title && (
            <p className="result-header__subtitle">{generation.job_title}</p>
          )}
        </div>
        <div className="result-actions">
          <button
            className="result-action result-action--copy"
            onClick={handleCopy}
            title="Copy to clipboard"
          >
            {copySuccess ? "✓ Copied!" : "📋 Copy"}
          </button>
          <button
            className="result-action result-action--txt"
            onClick={handleDownloadTxt}
            disabled={downloadingTxt}
            title="Download as TXT"
          >
            {downloadingTxt ? "⏳ Downloading..." : "📄 TXT"}
          </button>
          <button
            className="result-action result-action--pdf"
            onClick={handleDownloadPdf}
            disabled={downloadingPdf}
            title="Download as PDF"
          >
            {downloadingPdf ? "⏳ Downloading..." : "📑 PDF"}
          </button>
        </div>
      </div>

      <div className="result-content">
        <p className="result-text">{generation.output_text}</p>
      </div>

      <div className="result-note">
        💡 This letter mirrors your writing style without adding new experiences
      </div>

      {error && <Toast message={error} type="error" onClose={() => setError(null)} />}
    </div>
  );
}
