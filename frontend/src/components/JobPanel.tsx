import { useState } from "react";
import { supabase } from "../lib/supabase";
import { config } from "../lib/config";
import "./JobPanel.css";

interface Generation {
  generation_id: string;
  output_text: string;
  job_title: string | null;
  model: string;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  total_tokens: number | null;
  created_at: string;
  word_count: number;
}

interface JobPanelProps {
  disabled?: boolean;
  hasIndexedDocuments?: boolean;
  onGenerateComplete?: (generation: Generation) => void;
}

export function JobPanel({
  disabled,
  hasIndexedDocuments = false,
  onGenerateComplete,
}: JobPanelProps) {
  const [jobTitle, setJobTitle] = useState("");
  const [jobDescription, setJobDescription] = useState("");
  const [isGenerating, setIsGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleGenerate = async () => {
    if (!jobDescription.trim()) {
      setError("Please enter a job description");
      return;
    }

    setIsGenerating(true);
    setError(null);

    try {
      const {
        data: { session },
      } = await supabase.auth.getSession();
      if (!session) {
        throw new Error("Not authenticated");
      }

      const response = await fetch(`${config.apiBaseUrl}/api/generate`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${session.access_token}`,
        },
        body: JSON.stringify({
          job_title: jobTitle.trim() || null,
          job_description: jobDescription.trim(),
        }),
      });

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || "Failed to generate letter");
      }

      const data: Generation = await response.json();
      onGenerateComplete?.(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Generation failed");
    } finally {
      setIsGenerating(false);
    }
  };

  const isDisabled = disabled || isGenerating || !hasIndexedDocuments;

  return (
    <div className="job-panel">
      <h2 className="job-panel__title">Job Details</h2>
      <p className="job-panel__subtitle">
        Paste the job description to generate your personalized motivation letter
      </p>

      <div className="job-panel__form">
        <div className="job-panel__field">
          <label htmlFor="job-title">Job Title (Optional)</label>
          <input
            id="job-title"
            type="text"
            value={jobTitle}
            onChange={(e) => setJobTitle(e.target.value)}
            placeholder="e.g., Senior Software Engineer"
            disabled={disabled || isGenerating}
          />
        </div>

        <div className="job-panel__field">
          <label htmlFor="job-description">
            Job Description <span className="required">*</span>
          </label>
          <textarea
            id="job-description"
            value={jobDescription}
            onChange={(e) => setJobDescription(e.target.value)}
            placeholder="Paste the full job description here..."
            rows={12}
            disabled={disabled || isGenerating}
          />
          <p className="job-panel__hint">
            {jobDescription.trim().split(/\s+/).filter(Boolean).length} words
          </p>
        </div>

        {error && <div className="job-panel__error">{error}</div>}

        {!hasIndexedDocuments && !disabled && (
          <div className="job-panel__warning">
            ⚠️ Please upload and wait for at least one document to be indexed before generating
          </div>
        )}
      </div>

      <button
        className="job-panel__generate"
        onClick={handleGenerate}
        disabled={isDisabled}
      >
        {isGenerating ? "Generating..." : "Generate Motivation Letter"}
      </button>
    </div>
  );
}
