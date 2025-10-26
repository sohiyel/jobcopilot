import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { Session } from "@supabase/supabase-js";
import { useUsage } from "./useUsage";
import * as supabaseModule from "./supabase";

// Mock config module
vi.mock("./config", () => ({
  config: {
    apiBaseUrl: "http://localhost:8001",
    maxUploadMB: 5,
    supabase: {
      url: "http://localhost:54321",
      anonKey: "test-key",
    },
    upload: {
      allowedMimes: ["application/pdf"],
      allowedExtensions: [".pdf"],
    },
  },
  MAX_UPLOAD_BYTES: 5 * 1024 * 1024,
}));

// Mock Supabase client
vi.mock("./supabase", () => ({
  supabase: {
    auth: {
      getSession: vi.fn(),
    },
  },
}));

// Mock fetch
global.fetch = vi.fn() as typeof fetch;

describe("useUsage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    delete import.meta.env.VITE_API_BASE_URL;
  });

  afterEach(() => {
    vi.resetAllMocks();
  });

  it("initializes with loading state", () => {
    const mockGetSession = vi.fn().mockResolvedValue({
      data: { session: null },
    });

    vi.spyOn(supabaseModule.supabase.auth, "getSession").mockImplementation(mockGetSession);

    const { result } = renderHook(() => useUsage());

    expect(result.current.loading).toBe(true);
    expect(result.current.usage).toBe(null);
    expect(result.current.error).toBe(null);
  });

  it("fetches usage data successfully", async () => {
    const mockSession = {
      access_token: "mock-token",
    } as Session;

    const mockUsageData = {
      plan: "registered",
      file_cap: 5,
      files_used: 2,
      generation_cap: 3,
      generation_cap_type: "lifetime",
      generations_used: 1,
    };

    const mockGetSession = vi.fn().mockResolvedValue({
      data: { session: mockSession },
    });

    const mockFetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => mockUsageData,
    });

    vi.spyOn(supabaseModule.supabase.auth, "getSession").mockImplementation(mockGetSession);
    global.fetch = mockFetch as typeof fetch;

    const { result } = renderHook(() => useUsage());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    expect(result.current.usage).toEqual(mockUsageData);
    expect(result.current.error).toBe(null);
    expect(mockFetch).toHaveBeenCalledWith(
      "http://localhost:8001/api/usage",
      expect.objectContaining({
        headers: {
          Authorization: "Bearer mock-token",
        },
      })
    );
  });

  it("uses mock data when API returns error", async () => {
    const mockSession = {
      access_token: "mock-token",
    } as Session;

    const mockGetSession = vi.fn().mockResolvedValue({
      data: { session: mockSession },
    });

    const mockFetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 404,
    });

    vi.spyOn(supabaseModule.supabase.auth, "getSession").mockImplementation(mockGetSession);
    global.fetch = mockFetch as typeof fetch;

    const consoleWarnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});

    const { result } = renderHook(() => useUsage());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    // Should use mock data
    expect(result.current.usage).toEqual({
      plan: "registered",
      file_cap: 5,
      files_used: 0,
      generation_cap: 3,
      generation_cap_type: "lifetime",
      generations_used: 0,
    });
    expect(result.current.error).toBe(null);
    expect(consoleWarnSpy).toHaveBeenCalledWith(
      "Usage API not available, using mock data"
    );

    consoleWarnSpy.mockRestore();
  });

  it("uses mock data when session is not available", async () => {
    const mockGetSession = vi.fn().mockResolvedValue({
      data: { session: null },
    });

    vi.spyOn(supabaseModule.supabase.auth, "getSession").mockImplementation(mockGetSession);

    const consoleWarnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});

    const { result } = renderHook(() => useUsage());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    // Should use mock data
    expect(result.current.usage).toEqual({
      plan: "registered",
      file_cap: 5,
      files_used: 0,
      generation_cap: 3,
      generation_cap_type: "lifetime",
      generations_used: 0,
    });
    expect(result.current.error).toBe(null);

    consoleWarnSpy.mockRestore();
  });

  it("uses mock data when fetch throws error", async () => {
    const mockSession = {
      access_token: "mock-token",
    } as Session;

    const mockGetSession = vi.fn().mockResolvedValue({
      data: { session: mockSession },
    });

    const mockFetch = vi.fn().mockRejectedValue(new Error("Network error"));

    vi.spyOn(supabaseModule.supabase.auth, "getSession").mockImplementation(mockGetSession);
    global.fetch = mockFetch as typeof fetch;

    const consoleWarnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});

    const { result } = renderHook(() => useUsage());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    // Should use mock data
    expect(result.current.usage).toEqual({
      plan: "registered",
      file_cap: 5,
      files_used: 0,
      generation_cap: 3,
      generation_cap_type: "lifetime",
      generations_used: 0,
    });
    expect(result.current.error).toBe(null);
    expect(consoleWarnSpy).toHaveBeenCalled();

    consoleWarnSpy.mockRestore();
  });

  it("refetch function re-fetches usage data", async () => {
    const mockSession = {
      access_token: "mock-token",
    } as Session;

    const mockUsageData1 = {
      plan: "registered",
      file_cap: 5,
      files_used: 1,
      generation_cap: 3,
      generation_cap_type: "lifetime",
      generations_used: 0,
    };

    const mockUsageData2 = {
      plan: "registered",
      file_cap: 5,
      files_used: 2,
      generation_cap: 3,
      generation_cap_type: "lifetime",
      generations_used: 1,
    };

    const mockGetSession = vi.fn().mockResolvedValue({
      data: { session: mockSession },
    });

    const mockFetch = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        json: async () => mockUsageData1,
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => mockUsageData2,
      });

    vi.spyOn(supabaseModule.supabase.auth, "getSession").mockImplementation(mockGetSession);
    global.fetch = mockFetch as typeof fetch;

    const { result } = renderHook(() => useUsage());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    expect(result.current.usage).toEqual(mockUsageData1);

    // Refetch
    await result.current.refetch();

    await waitFor(() => {
      expect(result.current.usage).toEqual(mockUsageData2);
    });

    expect(mockFetch).toHaveBeenCalledTimes(2);
  });

  it("uses config.apiBaseUrl for API calls", async () => {
    const mockSession = {
      access_token: "mock-token",
    } as Session;

    const mockUsageData = {
      plan: "registered",
      file_cap: 5,
      files_used: 0,
      generation_cap: 3,
      generation_cap_type: "lifetime",
      generations_used: 0,
    };

    const mockGetSession = vi.fn().mockResolvedValue({
      data: { session: mockSession },
    });

    const mockFetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => mockUsageData,
    });

    vi.spyOn(supabaseModule.supabase.auth, "getSession").mockImplementation(mockGetSession);
    global.fetch = mockFetch as typeof fetch;

    const { result } = renderHook(() => useUsage());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    // Verify it uses the mocked config.apiBaseUrl
    expect(mockFetch).toHaveBeenCalledWith(
      "http://localhost:8001/api/usage",
      expect.any(Object)
    );
  });
});
