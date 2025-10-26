import { describe, it, expect, vi, afterEach } from "vitest";
import { render, screen, cleanup } from "@testing-library/react";
import { User } from "@supabase/supabase-js";
import App from "./App";
import * as useAuthModule from "./lib/useAuth";
import * as useUsageModule from "./lib/useUsage";

// Mock the hooks
vi.mock("./lib/useAuth");
vi.mock("./lib/useUsage");

describe("App", () => {
  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("renders the app header with JobCopilot title", () => {
    vi.spyOn(useAuthModule, "useAuth").mockReturnValue({
      user: { email: "test@example.com" } as User,
      session: null,
      loading: false,
      signUp: vi.fn(),
      signIn: vi.fn(),
      signOut: vi.fn(),
    });

    vi.spyOn(useUsageModule, "useUsage").mockReturnValue({
      usage: {
        plan: "registered",
        file_cap: 5,
        files_used: 0,
        generation_cap: 3,
        generation_cap_type: "lifetime",
        generations_used: 0,
      },
      loading: false,
      error: null,
      refetch: vi.fn(),
    });

    render(<App />);
    expect(screen.getByText("JobCopilot")).toBeInTheDocument();
  });

  it("displays user email in header", () => {
    vi.spyOn(useAuthModule, "useAuth").mockReturnValue({
      user: { email: "test@example.com" } as User,
      session: null,
      loading: false,
      signUp: vi.fn(),
      signIn: vi.fn(),
      signOut: vi.fn(),
    });

    vi.spyOn(useUsageModule, "useUsage").mockReturnValue({
      usage: null,
      loading: true,
      error: null,
      refetch: vi.fn(),
    });

    render(<App />);
    expect(screen.getByText("test@example.com")).toBeInTheDocument();
  });

  it("displays usage counters in footer when data is available", () => {
    vi.spyOn(useAuthModule, "useAuth").mockReturnValue({
      user: { email: "test@example.com" } as User,
      session: null,
      loading: false,
      signUp: vi.fn(),
      signIn: vi.fn(),
      signOut: vi.fn(),
    });

    vi.spyOn(useUsageModule, "useUsage").mockReturnValue({
      usage: {
        plan: "registered",
        file_cap: 5,
        files_used: 2,
        generation_cap: 3,
        generation_cap_type: "lifetime",
        generations_used: 1,
      },
      loading: false,
      error: null,
      refetch: vi.fn(),
    });

    render(<App />);
    expect(screen.getByText("Plan:")).toBeInTheDocument();
    expect(screen.getByText("registered")).toBeInTheDocument();
    expect(screen.getByText("Documents:")).toBeInTheDocument();
    expect(screen.getByText("2 / 5")).toBeInTheDocument();
    expect(screen.getByText("Generations:")).toBeInTheDocument();
    expect(screen.getByText("1 / 3")).toBeInTheDocument();
  });

  it("does not display footer when usage data is loading", () => {
    vi.spyOn(useAuthModule, "useAuth").mockReturnValue({
      user: { email: "test@example.com" } as User,
      session: null,
      loading: false,
      signUp: vi.fn(),
      signIn: vi.fn(),
      signOut: vi.fn(),
    });

    vi.spyOn(useUsageModule, "useUsage").mockReturnValue({
      usage: null,
      loading: true,
      error: null,
      refetch: vi.fn(),
    });

    render(<App />);
    expect(screen.queryByText("Plan:")).not.toBeInTheDocument();
  });

  it("renders sign out button", () => {
    vi.spyOn(useAuthModule, "useAuth").mockReturnValue({
      user: { email: "test@example.com" } as User,
      session: null,
      loading: false,
      signUp: vi.fn(),
      signIn: vi.fn(),
      signOut: vi.fn(),
    });

    vi.spyOn(useUsageModule, "useUsage").mockReturnValue({
      usage: null,
      loading: false,
      error: null,
      refetch: vi.fn(),
    });

    render(<App />);
    expect(screen.getByText("Sign Out")).toBeInTheDocument();
  });
});
