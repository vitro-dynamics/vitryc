import { Icon } from "../shared/ui";

declare const COMPANIONS: boolean;
export const showTools = COMPANIONS && !document.getElementById("studio-tour");

const tools = [
  ["Studio", "Decision playback"],
  ["Builder", "Rule builder"],
  ["Neural", "Neural lab"],
  ["Pilot", "Pilot report"],
] as const;
export const OfflineTools = () => (
  <ul className="tools">
    {tools.map(([file, label]) => (
      <li key={file}>
        <a
          href={`/tools/${file}.html`}
          target="_blank"
          rel="noopener noreferrer"
        >
          {label}
          <Icon name="out" />
          <span className="sr"> (opens in a new tab)</span>
        </a>
      </li>
    ))}
  </ul>
);
