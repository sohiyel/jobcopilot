/**
 * API client for backend communication
 */

import type { ChatRequest, ChatResponse } from "../types/chat";
import { config } from "./config";

export interface IngestTextRequest {
  text: string;
  title?: string;
  metadata?: Record<string, unknown>;
}

export interface IngestUrlRequest {
  url: string;
  timeout?: number;
}

export interface IngestResponse {
  document_id: string;
  title?: string;
  source_type: string;
  chunks_created: number;
  message: string;
}

export class APIError extends Error {
  constructor(
    message: string,
    public statusCode?: number,
    public details?: unknown
  ) {
    super(message);
    this.name = "APIError";
  }
}

function getBaseURL(): string {
  return config.apiBaseUrl;
}

export async function sendChatMessage(
  request: ChatRequest
): Promise<ChatResponse> {
  const baseUrl = getBaseURL();
  const url = `${baseUrl.replace(/\/$/, "")}/chat`;

  try {
    const response = await fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(request),
    });

    if (!response.ok) {
      let errorMessage = `Request failed with status ${response.status}`;
      let details: unknown = undefined;

      try {
        const errorData = await response.json();
        errorMessage = errorData.detail || errorMessage;
        details = errorData;
      } catch {
        // If JSON parsing fails, use default error message
      }

      throw new APIError(errorMessage, response.status, details);
    }

    const data = (await response.json()) as ChatResponse;
    return data;
  } catch (error) {
    if (error instanceof APIError) {
      throw error;
    }

    // Network errors or other fetch errors
    throw new APIError(
      `Network error: ${error instanceof Error ? error.message : "Unknown error"}`
    );
  }
}

export async function ingestText(
  request: IngestTextRequest
): Promise<IngestResponse> {
  const baseUrl = getBaseURL();
  const url = `${baseUrl.replace(/\/$/, "")}/rag/ingest/text`;

  try {
    const response = await fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(request),
    });

    if (!response.ok) {
      let errorMessage = `Request failed with status ${response.status}`;
      let details: unknown = undefined;

      try {
        const errorData = await response.json();
        errorMessage = errorData.detail || errorMessage;
        details = errorData;
      } catch {
        // If JSON parsing fails, use default error message
      }

      throw new APIError(errorMessage, response.status, details);
    }

    const data = (await response.json()) as IngestResponse;
    return data;
  } catch (error) {
    if (error instanceof APIError) {
      throw error;
    }

    throw new APIError(
      `Network error: ${error instanceof Error ? error.message : "Unknown error"}`
    );
  }
}

export async function ingestUrl(
  request: IngestUrlRequest
): Promise<IngestResponse> {
  const baseUrl = getBaseURL();
  const url = `${baseUrl.replace(/\/$/, "")}/rag/ingest/url`;

  try {
    const response = await fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(request),
    });

    if (!response.ok) {
      let errorMessage = `Request failed with status ${response.status}`;
      let details: unknown = undefined;

      try {
        const errorData = await response.json();
        errorMessage = errorData.detail || errorMessage;
        details = errorData;
      } catch {
        // If JSON parsing fails, use default error message
      }

      throw new APIError(errorMessage, response.status, details);
    }

    const data = (await response.json()) as IngestResponse;
    return data;
  } catch (error) {
    if (error instanceof APIError) {
      throw error;
    }

    throw new APIError(
      `Network error: ${error instanceof Error ? error.message : "Unknown error"}`
    );
  }
}
