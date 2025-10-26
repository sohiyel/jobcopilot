import { useState, useCallback, useMemo, useRef, useEffect } from "react";
import { useAuth } from "./lib/useAuth";
import { useUsage } from "./lib/useUsage";
import { UploadPanel } from "./components/UploadPanel";
import { JobPanel } from "./components/JobPanel";
import { ResultPanel } from "./components/ResultPanel";
import "./App.css";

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

export default function App() {
  const { user, signOut } = useAuth();
  const { usage, loading: usageLoading, error: usageError, refetch: refetchUsage } = useUsage();
  const [generation, setGeneration] = useState<Generation | null>(null);
  const [refetchError, setRefetchError] = useState<string | null>(null);

  // Debounce refetch to prevent multiple rapid calls
  const refetchTimeoutRef = useRef<NodeJS.Timeout | null>(null);

  // Cleanup timeout on unmount to prevent memory leaks
  useEffect(() => {
    return () => {
      if (refetchTimeoutRef.current) {
        clearTimeout(refetchTimeoutRef.current);
      }
    };
  }, []);

  const debouncedRefetch = useCallback(async () => {
    if (refetchTimeoutRef.current) {
      clearTimeout(refetchTimeoutRef.current);
    }

    return new Promise<void>((resolve, reject) => {
      refetchTimeoutRef.current = setTimeout(async () => {
        try {
          await refetchUsage();
          resolve();
        } catch (error) {
          reject(error);
        }
      }, 300); // 300ms debounce delay
    });
  }, [refetchUsage]);

  const handleSignOut = useCallback(async () => {
    try {
      await signOut();
    } catch (error) {
      console.error("Failed to sign out:", error);
    }
  }, [signOut]);

  const handleUploadComplete = useCallback(async () => {
    try {
      setRefetchError(null);
      await debouncedRefetch();
    } catch (error) {
      console.error("Failed to refresh usage:", error);
      setRefetchError("Failed to refresh usage data. Please refresh the page.");
    }
  }, [debouncedRefetch]);

  const handleGenerateComplete = useCallback(async (newGeneration: Generation) => {
    setGeneration(newGeneration);
    try {
      setRefetchError(null);
      await debouncedRefetch();
    } catch (error) {
      console.error("Failed to refresh usage:", error);
      setRefetchError("Failed to refresh usage data. Please refresh the page.");
    }
  }, [debouncedRefetch]);

  const getGenerationLimitDisplay = useMemo(() => {
    if (!usage) return "...";
    if (usage.generation_cap_type === "none") return "∞";
    return `${usage.generations_used} / ${usage.generation_cap}`;
  }, [usage]);

  const hasIndexedDocuments = useMemo(
    () => (usage ? usage.files_used > 0 : false),
    [usage]
  );

  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="app-header__content">
          <h1>JobCopilot</h1>
          <div className="app-header__info">
            <div className="app-header__user">
              {user?.email}
              <button className="sign-out-btn" onClick={handleSignOut}>
                Sign Out
              </button>
            </div>
          </div>
        </div>
      </header>

      <main className="app-content">
        {(usageError || refetchError) && (
          <div className="app-error" role="alert">
            <strong>Error:</strong> {usageError?.message || refetchError}
            <button
              className="app-error__retry"
              onClick={() => {
                setRefetchError(null);
                refetchUsage();
              }}
            >
              Retry
            </button>
          </div>
        )}

        <div className="app-layout">
          <div className="app-layout__column">
            <UploadPanel
              disabled={false}
              onUploadComplete={handleUploadComplete}
              onUsageChange={handleUploadComplete}
            />
          </div>

          <div className="app-layout__column">
            <JobPanel
              disabled={false}
              hasIndexedDocuments={hasIndexedDocuments}
              onGenerateComplete={handleGenerateComplete}
            />
          </div>

          <div className="app-layout__column">
            <ResultPanel generation={generation} />
          </div>
        </div>
      </main>

      {!usageLoading && usage && (
        <footer className="app-footer">
          <div className="app-footer__content">
            <div className="usage-badge">
              <span className="usage-badge__label">Plan:</span>
              <span className="usage-badge__value usage-badge__value--plan">
                {usage.plan}
              </span>
            </div>
            <div className="usage-badge">
              <span className="usage-badge__label">Documents:</span>
              <span className="usage-badge__value">
                {usage.files_used} / {usage.file_cap}
              </span>
            </div>
            <div className="usage-badge">
              <span className="usage-badge__label">Generations:</span>
              <span className="usage-badge__value">
                {getGenerationLimitDisplay}
              </span>
            </div>
          </div>
        </footer>
      )}
    </div>
  );
}
