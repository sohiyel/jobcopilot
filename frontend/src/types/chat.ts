/**
 * TypeScript types mirroring backend chat schemas
 */

export interface ChatRequest {
  message: string;
  session_id?: string;
  enable_rag?: boolean;
  enable_tools?: boolean;
  temperature?: number;
  max_tokens?: number;
  stream?: boolean;
}

export interface TokenUsage {
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
}

export interface Citation {
  document_id: string;
  title?: string;
  uri?: string;
}

export interface ChatResponse {
  message: string;
  session_id?: string;
  model: string;
  finish_reason?: string;
  usage?: TokenUsage;
  latency_ms?: number;
  provider?: string;
  citations?: Citation[];
  trace_url?: string;
}

export interface Message {
  role: "system" | "user" | "assistant" | "tool";
  content: string;
  citations?: Citation[];
  trace_url?: string;
  timestamp?: Date;
}
