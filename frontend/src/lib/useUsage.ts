import { useState, useEffect } from "react";
import { supabase } from "./supabase";
import { config } from "./config";

export interface UsageData {
  plan: "registered" | "subscribed" | "premium";
  file_cap: number;
  files_used: number;
  generation_cap: number | null;
  generation_cap_type: "lifetime" | "monthly" | "none";
  generations_used: number;
}

export function useUsage() {
  const [usage, setUsage] = useState<UsageData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);

  const fetchUsage = async () => {
    try {
      setLoading(true);
      setError(null);

      const {
        data: { session },
      } = await supabase.auth.getSession();

      if (!session) {
        throw new Error("Not authenticated");
      }

      const response = await fetch(`${config.apiBaseUrl}/api/usage`, {
        headers: {
          Authorization: `Bearer ${session.access_token}`,
        },
      });

      if (!response.ok) {
        // Use mock data if API is not available (B4 not implemented yet)
        console.warn("Usage API not available, using mock data");
        setUsage({
          plan: "registered",
          file_cap: 5,
          files_used: 0,
          generation_cap: 3,
          generation_cap_type: "lifetime",
          generations_used: 0,
        });
        return;
      }

      const data = await response.json();
      setUsage(data);
    } catch (err) {
      // Use mock data on error (API not implemented yet)
      console.warn("Usage API error, using mock data:", err);
      setUsage({
        plan: "registered",
        file_cap: 5,
        files_used: 0,
        generation_cap: 3,
        generation_cap_type: "lifetime",
        generations_used: 0,
      });
      setError(null); // Don't show error to user when using mock data
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchUsage();
  }, []);

  return {
    usage,
    loading,
    error,
    refetch: fetchUsage,
  };
}
