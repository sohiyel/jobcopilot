import { render, screen } from "@testing-library/react";
import { Message } from "./Message";
import type { Message as MessageType } from "../types/chat";

describe("Message", () => {
  it("renders user message", () => {
    const message: MessageType = {
      role: "user",
      content: "Hello, world!",
    };

    render(<Message message={message} />);

    expect(screen.getByText("user")).toBeInTheDocument();
    expect(screen.getByText("Hello, world!")).toBeInTheDocument();
  });

  it("renders assistant message", () => {
    const message: MessageType = {
      role: "assistant",
      content: "Hi there!",
    };

    render(<Message message={message} />);

    expect(screen.getByText("assistant")).toBeInTheDocument();
    expect(screen.getByText("Hi there!")).toBeInTheDocument();
  });

  it("renders citations when present", () => {
    const message: MessageType = {
      role: "assistant",
      content: "Based on the documentation...",
      citations: [
        {
          document_id: "doc-1",
          title: "User Guide",
          uri: "https://example.com/guide",
        },
      ],
    };

    render(<Message message={message} />);

    expect(screen.getByText("Sources:")).toBeInTheDocument();
    expect(screen.getByText("User Guide")).toBeInTheDocument();
  });

  it("renders trace link when present", () => {
    const message: MessageType = {
      role: "assistant",
      content: "Response",
      trace_url: "https://langsmith.example.com/trace/123",
    };

    render(<Message message={message} />);

    const link = screen.getByRole("link", { name: /view trace/i });
    expect(link).toHaveAttribute(
      "href",
      "https://langsmith.example.com/trace/123"
    );
  });

  it("does not render citations section when no citations", () => {
    const message: MessageType = {
      role: "assistant",
      content: "Response without citations",
    };

    render(<Message message={message} />);

    expect(screen.queryByText("Sources:")).not.toBeInTheDocument();
  });
});
