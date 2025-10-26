import { render, screen } from "@testing-library/react";
import { MessageList } from "./MessageList";
import type { Message } from "../types/chat";

describe("MessageList", () => {
  it("renders empty state when no messages", () => {
    render(<MessageList messages={[]} />);

    expect(
      screen.getByText(/no messages yet/i)
    ).toBeInTheDocument();
  });

  it("renders multiple messages", () => {
    const messages: Message[] = [
      { role: "user", content: "First message" },
      { role: "assistant", content: "Second message" },
    ];

    render(<MessageList messages={messages} />);

    expect(screen.getByText("First message")).toBeInTheDocument();
    expect(screen.getByText("Second message")).toBeInTheDocument();
  });

  it("shows loading indicator when loading", () => {
    const messages: Message[] = [
      { role: "user", content: "Waiting for response..." },
    ];

    render(<MessageList messages={messages} isLoading={true} />);

    expect(screen.getByLabelText(/loading response/i)).toBeInTheDocument();
  });

  it("does not show loading indicator when not loading", () => {
    const messages: Message[] = [
      { role: "user", content: "Message" },
    ];

    render(<MessageList messages={messages} isLoading={false} />);

    expect(screen.queryByLabelText(/loading response/i)).not.toBeInTheDocument();
  });
});
