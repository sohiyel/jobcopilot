import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ChatInput } from "./ChatInput";

describe("ChatInput", () => {
  it("renders with placeholder", () => {
    const mockOnSend = vi.fn();
    render(<ChatInput onSend={mockOnSend} placeholder="Type here..." />);

    expect(screen.getByPlaceholderText("Type here...")).toBeInTheDocument();
  });

  it("calls onSend when form is submitted", async () => {
    const user = userEvent.setup();
    const mockOnSend = vi.fn();
    render(<ChatInput onSend={mockOnSend} />);

    const textarea = screen.getByRole("textbox");
    await user.type(textarea, "Hello");

    const button = screen.getByRole("button", { name: /send/i });
    await user.click(button);

    expect(mockOnSend).toHaveBeenCalledWith("Hello");
  });

  it("clears input after sending", async () => {
    const user = userEvent.setup();
    const mockOnSend = vi.fn();
    render(<ChatInput onSend={mockOnSend} />);

    const textarea = screen.getByRole("textbox") as HTMLTextAreaElement;
    await user.type(textarea, "Test message");

    const button = screen.getByRole("button", { name: /send/i });
    await user.click(button);

    expect(textarea.value).toBe("");
  });

  it("disables send button when input is empty", () => {
    const mockOnSend = vi.fn();
    render(<ChatInput onSend={mockOnSend} />);

    const button = screen.getByRole("button", { name: /send/i });
    expect(button).toBeDisabled();
  });

  it("enables send button when input has content", async () => {
    const user = userEvent.setup();
    const mockOnSend = vi.fn();
    render(<ChatInput onSend={mockOnSend} />);

    const textarea = screen.getByRole("textbox");
    await user.type(textarea, "Some text");

    const button = screen.getByRole("button", { name: /send/i });
    expect(button).not.toBeDisabled();
  });

  it("does not send when disabled prop is true", async () => {
    const user = userEvent.setup();
    const mockOnSend = vi.fn();
    render(<ChatInput onSend={mockOnSend} disabled={true} />);

    const textarea = screen.getByRole("textbox");
    await user.type(textarea, "Message");

    const button = screen.getByRole("button", { name: /send/i });
    expect(button).toBeDisabled();
  });

  it("shows character count", async () => {
    const user = userEvent.setup();
    const mockOnSend = vi.fn();
    render(<ChatInput onSend={mockOnSend} maxLength={100} />);

    const textarea = screen.getByRole("textbox");
    await user.type(textarea, "Test");

    expect(screen.getByText(/4 \/ 100/)).toBeInTheDocument();
  });
});
