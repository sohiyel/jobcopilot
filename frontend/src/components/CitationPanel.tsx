/**
 * Citation panel component for displaying RAG sources
 */

import type { Citation } from "../types/chat";
import "./CitationPanel.css";

export interface CitationPanelProps {
  citations: Citation[];
}

export function CitationPanel({ citations }: CitationPanelProps) {
  if (!citations || citations.length === 0) {
    return null;
  }

  return (
    <aside className="citation-panel" aria-label="Sources and citations">
      <h3 className="citation-panel__title">Sources</h3>
      <ul className="citation-panel__list">
        {citations.map((citation, index) => (
          <li key={citation.document_id || index} className="citation-panel__item">
            <div className="citation-panel__content">
              {citation.uri ? (
                <a
                  href={citation.uri}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="citation-panel__link"
                >
                  {citation.title || citation.uri}
                </a>
              ) : (
                <span className="citation-panel__text">
                  {citation.title || citation.document_id}
                </span>
              )}
              <span className="citation-panel__id">
                ID: {citation.document_id}
              </span>
            </div>
          </li>
        ))}
      </ul>
    </aside>
  );
}
