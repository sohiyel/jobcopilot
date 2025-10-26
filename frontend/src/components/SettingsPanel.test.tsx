import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { SettingsPanel } from "./SettingsPanel";
import type { ChatSettings } from "../lib/useChat";

describe("SettingsPanel", () => {
  const defaultSettings: ChatSettings = {
    enableRag: false,
    enableTools: false,
  };

  it("renders RAG and Web Search toggles", () => {
    const mockOnChange = vi.fn();
    render(
      <SettingsPanel
        settings={defaultSettings}
        onSettingsChange={mockOnChange}
      />
    );

    expect(screen.getByLabelText(/enable rag/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/enable web search/i)).toBeInTheDocument();
  });

  it("reflects current settings state", () => {
    const mockOnChange = vi.fn();
    const settings: ChatSettings = {
      enableRag: true,
      enableTools: false,
    };

    render(
      <SettingsPanel settings={settings} onSettingsChange={mockOnChange} />
    );

    const ragCheckbox = screen.getByLabelText(/enable rag/i) as HTMLInputElement;
    const toolsCheckbox = screen.getByLabelText(/enable web search/i) as HTMLInputElement;

    expect(ragCheckbox.checked).toBe(true);
    expect(toolsCheckbox.checked).toBe(false);
  });

  it("calls onSettingsChange when RAG is toggled", async () => {
    const user = userEvent.setup();
    const mockOnChange = vi.fn();
    render(
      <SettingsPanel
        settings={defaultSettings}
        onSettingsChange={mockOnChange}
      />
    );

    const ragCheckbox = screen.getByLabelText(/enable rag/i);
    await user.click(ragCheckbox);

    expect(mockOnChange).toHaveBeenCalledWith({ enableRag: true });
  });

  it("calls onSettingsChange when Web Search is toggled", async () => {
    const user = userEvent.setup();
    const mockOnChange = vi.fn();
    render(
      <SettingsPanel
        settings={defaultSettings}
        onSettingsChange={mockOnChange}
      />
    );

    const toolsCheckbox = screen.getByLabelText(/enable web search/i);
    await user.click(toolsCheckbox);

    expect(mockOnChange).toHaveBeenCalledWith({ enableTools: true });
  });

  it("disables checkboxes when disabled prop is true", () => {
    const mockOnChange = vi.fn();
    render(
      <SettingsPanel
        settings={defaultSettings}
        onSettingsChange={mockOnChange}
        disabled={true}
      />
    );

    const ragCheckbox = screen.getByLabelText(/enable rag/i) as HTMLInputElement;
    const toolsCheckbox = screen.getByLabelText(/enable web search/i) as HTMLInputElement;

    expect(ragCheckbox.disabled).toBe(true);
    expect(toolsCheckbox.disabled).toBe(true);
  });
});
