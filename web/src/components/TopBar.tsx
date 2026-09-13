import type { ReactNode } from "react";
import { IconMoon, IconSun } from "./Icons";
import type { Theme } from "../lib/theme";

interface Props {
  theme: Theme;
  onTheme: () => void;
  /** Left slot: the search pill, or a back control on the detail view. */
  children?: ReactNode;
  /** Monospace status items rendered right of centre, separated by dots. */
  status?: string[];
  /** Magenta dot before the status run — pantry mode uses it as its signature. */
  live?: boolean;
}

export default function TopBar({ theme, onTheme, children, status, live }: Props) {
  return (
    <header className="top">
      {children}
      {status && status.length > 0 && (
        <div className="status">
          {live && <span className="dot" />}
          {status.map((s, i) => (
            <span key={s}>
              {i > 0 && <span className="sep">&nbsp;·&nbsp;</span>}
              {s}
            </span>
          ))}
        </div>
      )}
      <button
        className="tog"
        onClick={onTheme}
        style={{ marginLeft: status && status.length ? 0 : "auto" }}
      >
        {theme === "dark" ? <IconSun s={14} /> : <IconMoon s={14} />}
        {theme === "dark" ? "Dark" : "Light"}
      </button>
    </header>
  );
}
