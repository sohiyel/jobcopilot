import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { User, Session } from "@supabase/supabase-js";
import { useAuth } from "./useAuth";
import * as supabaseModule from "./supabase";

// Mock Supabase client
vi.mock("./supabase", () => ({
  supabase: {
    auth: {
      getSession: vi.fn(),
      onAuthStateChange: vi.fn(),
      signUp: vi.fn(),
      signInWithPassword: vi.fn(),
      signOut: vi.fn(),
    },
  },
}));

describe("useAuth", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("initializes with loading state", () => {
    const mockGetSession = vi.fn().mockResolvedValue({
      data: { session: null },
    });

    const mockOnAuthStateChange = vi.fn().mockReturnValue({
      data: { subscription: { unsubscribe: vi.fn() } },
    });

    vi.spyOn(supabaseModule.supabase.auth, "getSession").mockImplementation(mockGetSession);
    vi.spyOn(supabaseModule.supabase.auth, "onAuthStateChange").mockImplementation(
      mockOnAuthStateChange
    );

    const { result } = renderHook(() => useAuth());

    expect(result.current.loading).toBe(true);
    expect(result.current.user).toBe(null);
    expect(result.current.session).toBe(null);
  });

  it("sets user and session after successful getSession", async () => {
    const mockUser = { id: "123", email: "test@example.com" } as User;
    const mockSession = { user: mockUser, access_token: "token" } as Session;

    const mockGetSession = vi.fn().mockResolvedValue({
      data: { session: mockSession },
    });

    const mockOnAuthStateChange = vi.fn().mockReturnValue({
      data: { subscription: { unsubscribe: vi.fn() } },
    });

    vi.spyOn(supabaseModule.supabase.auth, "getSession").mockImplementation(mockGetSession);
    vi.spyOn(supabaseModule.supabase.auth, "onAuthStateChange").mockImplementation(
      mockOnAuthStateChange
    );

    const { result } = renderHook(() => useAuth());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    expect(result.current.user).toEqual(mockUser);
    expect(result.current.session).toEqual(mockSession);
  });

  it("updates user when auth state changes", async () => {
    const mockUser = { id: "123", email: "test@example.com" } as User;
    const mockSession = { user: mockUser, access_token: "token" } as Session;

    let authStateCallback: ((event: string, session: Session | null) => void) | null = null;

    const mockGetSession = vi.fn().mockResolvedValue({
      data: { session: null },
    });

    const mockOnAuthStateChange = vi.fn().mockImplementation((callback) => {
      authStateCallback = callback;
      return {
        data: { subscription: { unsubscribe: vi.fn() } },
      };
    });

    vi.spyOn(supabaseModule.supabase.auth, "getSession").mockImplementation(mockGetSession);
    vi.spyOn(supabaseModule.supabase.auth, "onAuthStateChange").mockImplementation(
      mockOnAuthStateChange
    );

    const { result } = renderHook(() => useAuth());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    expect(result.current.user).toBe(null);

    // Simulate auth state change
    if (authStateCallback) {
      authStateCallback("SIGNED_IN", mockSession);
    }

    await waitFor(() => {
      expect(result.current.user).toEqual(mockUser);
      expect(result.current.session).toEqual(mockSession);
    });
  });

  it("signUp calls supabase.auth.signUp", async () => {
    const mockSignUp = vi.fn().mockResolvedValue({
      data: { user: null, session: null },
      error: null,
    });

    const mockGetSession = vi.fn().mockResolvedValue({
      data: { session: null },
    });

    const mockOnAuthStateChange = vi.fn().mockReturnValue({
      data: { subscription: { unsubscribe: vi.fn() } },
    });

    vi.spyOn(supabaseModule.supabase.auth, "signUp").mockImplementation(mockSignUp);
    vi.spyOn(supabaseModule.supabase.auth, "getSession").mockImplementation(mockGetSession);
    vi.spyOn(supabaseModule.supabase.auth, "onAuthStateChange").mockImplementation(
      mockOnAuthStateChange
    );

    const { result } = renderHook(() => useAuth());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    const { data, error } = await result.current.signUp("test@example.com", "password123");

    expect(mockSignUp).toHaveBeenCalledWith({
      email: "test@example.com",
      password: "password123",
    });
    expect(error).toBe(null);
    expect(data).toBeDefined();
  });

  it("signIn calls supabase.auth.signInWithPassword", async () => {
    const mockSignIn = vi.fn().mockResolvedValue({
      data: { user: null, session: null },
      error: null,
    });

    const mockGetSession = vi.fn().mockResolvedValue({
      data: { session: null },
    });

    const mockOnAuthStateChange = vi.fn().mockReturnValue({
      data: { subscription: { unsubscribe: vi.fn() } },
    });

    vi.spyOn(supabaseModule.supabase.auth, "signInWithPassword").mockImplementation(mockSignIn);
    vi.spyOn(supabaseModule.supabase.auth, "getSession").mockImplementation(mockGetSession);
    vi.spyOn(supabaseModule.supabase.auth, "onAuthStateChange").mockImplementation(
      mockOnAuthStateChange
    );

    const { result } = renderHook(() => useAuth());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    const { data, error } = await result.current.signIn("test@example.com", "password123");

    expect(mockSignIn).toHaveBeenCalledWith({
      email: "test@example.com",
      password: "password123",
    });
    expect(error).toBe(null);
    expect(data).toBeDefined();
  });

  it("signOut calls supabase.auth.signOut", async () => {
    const mockSignOut = vi.fn().mockResolvedValue({ error: null });

    const mockGetSession = vi.fn().mockResolvedValue({
      data: { session: null },
    });

    const mockOnAuthStateChange = vi.fn().mockReturnValue({
      data: { subscription: { unsubscribe: vi.fn() } },
    });

    vi.spyOn(supabaseModule.supabase.auth, "signOut").mockImplementation(mockSignOut);
    vi.spyOn(supabaseModule.supabase.auth, "getSession").mockImplementation(mockGetSession);
    vi.spyOn(supabaseModule.supabase.auth, "onAuthStateChange").mockImplementation(
      mockOnAuthStateChange
    );

    const { result } = renderHook(() => useAuth());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    const { error } = await result.current.signOut();

    expect(mockSignOut).toHaveBeenCalled();
    expect(error).toBe(null);
  });

  it("unsubscribes from auth state changes on unmount", () => {
    const mockUnsubscribe = vi.fn();

    const mockGetSession = vi.fn().mockResolvedValue({
      data: { session: null },
    });

    const mockOnAuthStateChange = vi.fn().mockReturnValue({
      data: { subscription: { unsubscribe: mockUnsubscribe } },
    });

    vi.spyOn(supabaseModule.supabase.auth, "getSession").mockImplementation(mockGetSession);
    vi.spyOn(supabaseModule.supabase.auth, "onAuthStateChange").mockImplementation(
      mockOnAuthStateChange
    );

    const { unmount } = renderHook(() => useAuth());

    unmount();

    expect(mockUnsubscribe).toHaveBeenCalled();
  });
});
