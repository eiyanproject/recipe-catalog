import { useEffect, useState } from "react";

export type Theme = "dark" | "light";

const KEY = "rc-theme";

function initial(): Theme {
  // Stored choice wins; otherwise follow the OS. Wrapped because storage
  // throws outright in some privacy modes rather than returning null.
  try {
    const v = localStorage.getItem(KEY);
    if (v === "dark" || v === "light") return v;
  } catch {
    /* no stored preference available */
  }
  return window.matchMedia?.("(prefers-color-scheme: light)").matches
    ? "light"
    : "dark";
}

export function useTheme(): [Theme, () => void] {
  const [theme, setTheme] = useState<Theme>(initial);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem(KEY, theme);
    } catch {
      /* preference is session-only */
    }
  }, [theme]);

  return [theme, () => setTheme((t) => (t === "dark" ? "light" : "dark"))];
}
