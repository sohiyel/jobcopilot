/**
 * Frontend configuration constants.
 * Centralizes environment variable access and default values.
 */

export const config = {
  /** API base URL for backend requests */
  apiBaseUrl: import.meta.env.VITE_API_BASE_URL || "http://localhost:8001",

  /** Maximum upload size in MB */
  maxUploadMB: parseInt(import.meta.env.VITE_MAX_UPLOAD_MB || "5", 10),

  /** Supabase configuration */
  supabase: {
    url: import.meta.env.VITE_SUPABASE_URL,
    anonKey: import.meta.env.VITE_SUPABASE_ANON_KEY,
  },

  /** Allowed file types for upload */
  upload: {
    allowedMimes: [
      "application/pdf",
      "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      "text/plain",
    ],
    allowedExtensions: [".pdf", ".docx", ".txt"],
  },
} as const;

/** Maximum upload size in bytes (derived from config) */
export const MAX_UPLOAD_BYTES = config.maxUploadMB * 1024 * 1024;
