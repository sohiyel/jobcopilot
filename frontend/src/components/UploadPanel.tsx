import { useState, useRef, useEffect } from "react";
import { supabase } from "../lib/supabase";
import { config, MAX_UPLOAD_BYTES } from "../lib/config";
import "./UploadPanel.css";

interface Document {
  id: string;
  file_name: string;
  status: "uploaded" | "indexed" | "failed";
  size_bytes: number;
  created_at: string;
}

interface UploadPanelProps {
  disabled?: boolean;
  onUploadComplete?: () => void;
  onUsageChange?: () => void;
}

const MAX_UPLOAD_MB = config.maxUploadMB;
const ALLOWED_TYPES = config.upload.allowedMimes;
const ALLOWED_EXTENSIONS = config.upload.allowedExtensions;

export function UploadPanel({ disabled, onUploadComplete, onUsageChange }: UploadPanelProps) {
  const [documents, setDocuments] = useState<Document[]>([]);
  const [dragActive, setDragActive] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [deleteConfirmId, setDeleteConfirmId] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Track previously indexed document IDs to detect when new documents are indexed
  const previousIndexedIdsRef = useRef<Set<string>>(new Set());

  // Auto-refresh documents while any are processing
  useEffect(() => {
    const hasProcessing = documents.some((doc) => doc.status === "uploaded");

    if (hasProcessing) {
      const interval = setInterval(() => {
        loadDocuments();
      }, 3000); // Poll every 3 seconds

      return () => clearInterval(interval);
    }
  }, [documents]);

  // Detect when documents transition to 'indexed' status and trigger usage refresh
  useEffect(() => {
    const currentIndexedIds = new Set(
      documents.filter((doc) => doc.status === "indexed").map((doc) => doc.id)
    );

    // Check if any new documents were indexed
    const newlyIndexed = [...currentIndexedIds].filter(
      (id) => !previousIndexedIdsRef.current.has(id)
    );

    if (newlyIndexed.length > 0) {
      // New documents were indexed, trigger usage refresh
      onUsageChange?.();
    }

    // Update the ref for next comparison
    previousIndexedIdsRef.current = currentIndexedIds;
  }, [documents, onUsageChange]);

  // Load documents on mount
  useEffect(() => {
    loadDocuments();
  }, []);

  const loadDocuments = async () => {
    try {
      const {
        data: { session },
      } = await supabase.auth.getSession();
      if (!session) return;

      const response = await fetch(`${config.apiBaseUrl}/api/documents`, {
        headers: {
          Authorization: `Bearer ${session.access_token}`,
        },
      });

      if (response.ok) {
        const data = await response.json();
        setDocuments(data.documents || []);
      }
    } catch (err) {
      console.error("Failed to load documents:", err);
    }
  };

  const validateFile = (file: File): string | null => {
    if (file.size > MAX_UPLOAD_BYTES) {
      return `File size exceeds ${MAX_UPLOAD_MB}MB limit`;
    }

    const hasValidType = (ALLOWED_TYPES as readonly string[]).includes(file.type);
    const hasValidExtension = ALLOWED_EXTENSIONS.some((ext) =>
      file.name.toLowerCase().endsWith(ext)
    );

    if (!hasValidType && !hasValidExtension) {
      return "Invalid file type. Allowed: PDF, DOCX, TXT";
    }

    return null;
  };

  const handleFileUpload = async (file: File) => {
    const validationError = validateFile(file);
    if (validationError) {
      setError(validationError);
      return;
    }

    setUploading(true);
    setError(null);

    try {
      const {
        data: { session },
      } = await supabase.auth.getSession();
      if (!session) {
        throw new Error("Not authenticated");
      }

      // Upload to Supabase Storage
      const fileName = `${session.user.id}/${Date.now()}-${file.name}`;
      const { error: uploadError } = await supabase.storage
        .from("letters")
        .upload(fileName, file);

      if (uploadError) {
        throw uploadError;
      }

      // Register the upload with the backend
      const response = await fetch(`${config.apiBaseUrl}/api/upload/register`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${session.access_token}`,
        },
        body: JSON.stringify({
          file_name: file.name,
          storage_path: fileName,
          mime: file.type,
          size_bytes: file.size,
        }),
      });

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || "Failed to register upload");
      }

      await loadDocuments();
      onUploadComplete?.();
    } catch (err) {
      // Provide specific error messages based on error type
      if (err instanceof Error) {
        if (err.message.includes("Not authenticated")) {
          setError("Authentication required. Please sign in again.");
        } else if (err.message.includes("quota") || err.message.includes("limit")) {
          setError("Upload quota exceeded. Please upgrade your plan or delete old files.");
        } else if (err.message.includes("network") || err.message.includes("fetch")) {
          setError("Network error. Please check your connection and try again.");
        } else if (err.message.includes("413") || err.message.includes("too large")) {
          setError(`File too large. Maximum size is ${MAX_UPLOAD_MB}MB.`);
        } else {
          setError(err.message);
        }
      } else {
        setError("Upload failed. Please try again.");
      }
    } finally {
      setUploading(false);
    }
  };

  const handleDrag = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === "dragenter" || e.type === "dragover") {
      setDragActive(true);
    } else if (e.type === "dragleave") {
      setDragActive(false);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);

    if (disabled || uploading) return;

    const files = Array.from(e.dataTransfer.files);
    if (files.length > 0) {
      handleFileUpload(files[0]);
    }
  };

  const handleFileInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (files && files.length > 0) {
      handleFileUpload(files[0]);
    }
  };

  const formatFileSize = (bytes: number) => {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  };

  const getStatusBadge = (status: Document["status"]) => {
    const badges = {
      uploaded: { label: "Processing", className: "status--processing" },
      indexed: { label: "Ready", className: "status--ready" },
      failed: { label: "Failed", className: "status--failed" },
    };
    return badges[status] || badges.uploaded;
  };

  const handleDeleteClick = (documentId: string) => {
    setDeleteConfirmId(documentId);
    setError(null);
  };

  const handleDeleteConfirm = async (documentId: string) => {
    setDeletingId(documentId);
    setDeleteConfirmId(null);
    setError(null);

    try {
      const {
        data: { session },
      } = await supabase.auth.getSession();
      if (!session) {
        throw new Error("Not authenticated");
      }

      const response = await fetch(`${config.apiBaseUrl}/api/documents/${documentId}`, {
        method: "DELETE",
        headers: {
          Authorization: `Bearer ${session.access_token}`,
        },
      });

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || "Failed to delete document");
      }

      // Refresh documents and usage
      await loadDocuments();
      onUsageChange?.();
    } catch (err) {
      if (err instanceof Error) {
        if (err.message.includes("Not authenticated")) {
          setError("Authentication required. Please sign in again.");
        } else if (err.message.includes("not found")) {
          setError("Document not found or already deleted.");
        } else {
          setError(err.message);
        }
      } else {
        setError("Failed to delete document. Please try again.");
      }
    } finally {
      setDeletingId(null);
    }
  };

  const handleDeleteCancel = () => {
    setDeleteConfirmId(null);
  };

  return (
    <div className="upload-panel">
      <h2 className="upload-panel__title">Upload Documents</h2>
      <p className="upload-panel__subtitle">
        Upload your prior motivation letters (PDF, DOCX, TXT) - Max {MAX_UPLOAD_MB}MB
      </p>

      <div
        className={`upload-dropzone ${dragActive ? "upload-dropzone--active" : ""} ${disabled || uploading ? "upload-dropzone--disabled" : ""}`}
        onDragEnter={handleDrag}
        onDragLeave={handleDrag}
        onDragOver={handleDrag}
        onDrop={handleDrop}
        onClick={() => !disabled && !uploading && fileInputRef.current?.click()}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            !disabled && !uploading && fileInputRef.current?.click();
          }
        }}
        role="button"
        tabIndex={disabled || uploading ? -1 : 0}
      >
        <input
          ref={fileInputRef}
          type="file"
          accept={ALLOWED_EXTENSIONS.join(",")}
          onChange={handleFileInputChange}
          disabled={disabled || uploading}
          style={{ display: "none" }}
        />
        <div className="upload-dropzone__icon">📄</div>
        <p className="upload-dropzone__text">
          {uploading ? "Uploading..." : "Drag & drop or click to upload"}
        </p>
        <p className="upload-dropzone__hint">PDF, DOCX, TXT (max {MAX_UPLOAD_MB}MB)</p>
      </div>

      {error && <div className="upload-error">{error}</div>}

      {documents.length > 0 && (
        <div className="upload-list">
          <h3 className="upload-list__title">Your Documents</h3>
          {documents.map((doc) => {
            const statusBadge = getStatusBadge(doc.status);
            const isDeleting = deletingId === doc.id;
            const showConfirm = deleteConfirmId === doc.id;

            return (
              <div key={doc.id} className="upload-item">
                <div className="upload-item__info">
                  <p className="upload-item__name">{doc.file_name}</p>
                  <p className="upload-item__meta">
                    {formatFileSize(doc.size_bytes)} •{" "}
                    {new Date(doc.created_at).toLocaleDateString()}
                  </p>
                </div>
                <div className="upload-item__actions">
                  <span className={`upload-item__status ${statusBadge.className}`}>
                    {statusBadge.label}
                  </span>
                  {showConfirm ? (
                    <div className="upload-item__confirm">
                      <button
                        className="upload-item__confirm-btn upload-item__confirm-btn--yes"
                        onClick={() => handleDeleteConfirm(doc.id)}
                        disabled={isDeleting}
                      >
                        Delete
                      </button>
                      <button
                        className="upload-item__confirm-btn upload-item__confirm-btn--no"
                        onClick={handleDeleteCancel}
                        disabled={isDeleting}
                      >
                        Cancel
                      </button>
                    </div>
                  ) : (
                    <button
                      className="upload-item__delete"
                      onClick={() => handleDeleteClick(doc.id)}
                      disabled={isDeleting || uploading}
                      title="Delete document"
                      aria-label={`Delete ${doc.file_name}`}
                    >
                      {isDeleting ? "..." : "🗑️"}
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
