import { describe, it, expect, vi, beforeEach } from "vitest";
import { sendChatMessage, APIError } from "./api";

describe("API client", () => {
  beforeEach(() => {
    // Reset fetch mocks
    global.fetch = vi.fn();
  });

  it("sends chat message successfully", async () => {
    const mockResponse = {
      message: "Hello!",
      session_id: "test-session",
      model: "gpt-4o-mini",
      finish_reason: "stop",
    };

    (global.fetch as ReturnType<typeof vi.fn>).mockResolvedValueOnce({
      ok: true,
      json: async () => mockResponse,
    });

    const result = await sendChatMessage({
      message: "Hi",
      session_id: "test-session",
    });

    expect(result).toEqual(mockResponse);
    expect(global.fetch).toHaveBeenCalledWith(
      expect.stringContaining("/chat"),
      expect.objectContaining({
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: "Hi",
          session_id: "test-session",
        }),
      })
    );
  });

  it("throws APIError on HTTP error", async () => {
    (global.fetch as ReturnType<typeof vi.fn>).mockResolvedValueOnce({
      ok: false,
      status: 400,
      json: async () => ({ detail: "Bad request" }),
    });

    await expect(
      sendChatMessage({ message: "Test" })
    ).rejects.toThrow(APIError);
  });

  it("throws APIError on network error", async () => {
    (global.fetch as ReturnType<typeof vi.fn>).mockRejectedValueOnce(
      new Error("Network error")
    );

    await expect(
      sendChatMessage({ message: "Test" })
    ).rejects.toThrow(APIError);
  });

  it("includes RAG and tools flags in request", async () => {
    const mockResponse = {
      message: "Response",
      model: "gpt-4o-mini",
    };

    (global.fetch as ReturnType<typeof vi.fn>).mockResolvedValueOnce({
      ok: true,
      json: async () => mockResponse,
    });

    await sendChatMessage({
      message: "Test",
      enable_rag: true,
      enable_tools: true,
    });

    expect(global.fetch).toHaveBeenCalledWith(
      expect.any(String),
      expect.objectContaining({
        body: JSON.stringify({
          message: "Test",
          enable_rag: true,
          enable_tools: true,
        }),
      })
    );
  });
});
