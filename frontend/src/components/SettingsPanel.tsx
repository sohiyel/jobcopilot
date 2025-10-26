/**
 * Settings panel with RAG and Web Search toggles
 */

import type { ChatSettings } from "../lib/useChat";
import "./SettingsPanel.css";

export interface SettingsPanelProps {
  settings: ChatSettings;
  onSettingsChange: (settings: Partial<ChatSettings>) => void;
  disabled?: boolean;
}

export function SettingsPanel({
  settings,
  onSettingsChange,
  disabled = false,
}: SettingsPanelProps) {
  return (
    <div className="settings-panel">
      <h3 className="settings-panel__title">Settings</h3>
      <div className="settings-panel__controls">
        <label className="settings-panel__toggle">
          <input
            type="checkbox"
            checked={settings.enableRag}
            onChange={(e) => onSettingsChange({ enableRag: e.target.checked })}
            disabled={disabled}
            aria-label="Enable RAG retrieval"
          />
          <span className="settings-panel__label">
            <strong>RAG</strong>
            <small>Retrieve relevant context from knowledge base</small>
          </span>
        </label>

        <label className="settings-panel__toggle">
          <input
            type="checkbox"
            checked={settings.enableTools}
            onChange={(e) =>
              onSettingsChange({ enableTools: e.target.checked })
            }
            disabled={disabled}
            aria-label="Enable web search tool"
          />
          <span className="settings-panel__label">
            <strong>Web Search</strong>
            <small>Allow agent to search the web for information</small>
          </span>
        </label>
      </div>
    </div>
  );
}
