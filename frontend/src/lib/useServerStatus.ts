import { useEffect, useState } from "react";
import { config } from "./config";

export interface StatusPayload {
  status: string;
  app?: string;
  environment?: string;
}

export function useServerStatus() {
  const [statusPayload, setStatusPayload] = useState<StatusPayload | undefined>();
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<Error | undefined>();

  useEffect(() => {
    const controller = new AbortController();

    async function fetchStatus() {
      try {
        const response = await fetch(`${config.apiBaseUrl.replace(/\/$/, "")}/status`, {
          signal: controller.signal,
        });
        if (!response.ok) {
          throw new Error(`Status request failed with code ${response.status}`);
        }
        const payload = (await response.json()) as StatusPayload;
        setStatusPayload(payload);
      } catch (err) {
        if ((err as Error).name === "AbortError") {
          return;
        }
        setError(err as Error);
      } finally {
        setIsLoading(false);
      }
    }

    fetchStatus();

    return () => controller.abort();
  }, []);

  return { statusPayload, isLoading, error } as const;
}
