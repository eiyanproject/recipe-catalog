import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { IconX } from "../components/Icons";
import TopBar from "../components/TopBar";
import { api, type PantryResponse } from "../lib/api";
import type { Theme } from "../lib/theme";

const SUGGEST = [
  "chicken",
  "eggs",
  "rice",
  "onion",
  "garlic",
  "tomato",
  "potato",
  "cheese",
  "butter",
  "flour",
];

const BUDGETS: [number, string][] = [
  [0, "Nothing extra"],
  [1, "1 item"],
  [2, "2 items"],
  [3, "3 items"],
  [5, "5 items"],
];

function humanTime(min: number | null): string {
  if (min == null) return "—";
  if (min < 60) return `${min} min`;
  const h = Math.floor(min / 60);
  const m = min % 60;
  return m ? `${h}h ${m}m` : `${h}h`;
}

export default function PantryPage({
  theme,
  onTheme,
}: {
  theme: Theme;
  onTheme: () => void;
}) {
  const [params, setParams] = useSearchParams();
  const nav = useNavigate();
  const [items, setItems] = useState<string[]>(params.getAll("have"));
  const [draft, setDraft] = useState("");
  const [budget, setBudget] = useState(Number(params.get("max_missing") ?? 2));
  const [data, setData] = useState<PantryResponse | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const p = new URLSearchParams();
    items.forEach((i) => p.append("have", i));
    p.set("max_missing", String(budget));
    setParams(p, { replace: true });

    if (items.length === 0) {
      setData(null);
      return;
    }
    let dead = false;
    setLoading(true);
    api
      .pantry({ have: items, max_missing: budget, min_matched: 2, limit: 36 })
      .then((r) => !dead && setData(r))
      .catch(() => !dead && setData(null))
      .finally(() => !dead && setLoading(false));
    return () => {
      dead = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [items.join("|"), budget]);

  const add = (raw: string) => {
    const v = raw.trim().toLowerCase();
    if (v && !items.includes(v)) setItems([...items, v]);
    setDraft("");
  };

  return (
    <>
      <TopBar
        theme={theme}
        onTheme={onTheme}
        status={["PANTRY MODE", "WORD INDEX"]}
        live
      >
        <div style={{ flex: 1 }} />
      </TopBar>

      <div className="content">
        <div>
          <h1>What can I cook tonight?</h1>
          <p className="sub">
            List what you have. Results rank by how few extra items you would need to
            buy. Staples — salt, water, oil — are assumed and ignored.
          </p>
        </div>

        <div className="tagbox">
          {items.map((i) => (
            <span className="tok" key={i}>
              {i}
              <button
                onClick={() => setItems(items.filter((x) => x !== i))}
                aria-label={`Remove ${i}`}
              >
                <IconX />
              </button>
            </span>
          ))}
          <input
            value={draft}
            placeholder={items.length ? "Add another…" : "chicken, rice, onion…"}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === ",") {
                e.preventDefault();
                add(draft);
              } else if (e.key === "Backspace" && !draft && items.length) {
                setItems(items.slice(0, -1));
              }
            }}
            aria-label="Add a pantry ingredient"
            autoFocus
          />
        </div>

        {items.length === 0 ? (
          <div className="chips">
            {SUGGEST.map((s) => (
              <button key={s} className="chip" onClick={() => add(s)}>
                + {s}
              </button>
            ))}
          </div>
        ) : (
          <div className="ctl">
            <span className="lbl">Willing to buy</span>
            <div className="seg mg">
              {BUDGETS.map(([v, l]) => (
                <button
                  key={v}
                  className={budget === v ? "on" : ""}
                  onClick={() => setBudget(v)}
                >
                  {l}
                </button>
              ))}
            </div>
            {data && (
              <span className="lbl" style={{ marginLeft: "auto" }}>
                {data.results.length} matches · {data.took_ms} ms
              </span>
            )}
          </div>
        )}

        {loading ? (
          <div className="grid">
            {Array.from({ length: 8 }).map((_, i) => (
              <div className="skel" key={i} />
            ))}
          </div>
        ) : data && data.results.length > 0 ? (
          <div className="grid">
            {data.results.map((r) => (
              <article
                className={"card" + (r.missing === 0 ? " done" : "")}
                key={r.id}
                onClick={() => nav(`/recipe/${r.id}`)}
                role="link"
                tabIndex={0}
                onKeyDown={(e) => e.key === "Enter" && nav(`/recipe/${r.id}`)}
              >
                <p className="ct">{r.title}</p>

                <span className={"badge " + (r.missing === 0 ? "ok" : "gap")}>
                  {r.missing === 0
                    ? "You have everything"
                    : `${r.missing} more ${r.missing === 1 ? "item" : "items"}`}
                </span>

                <span className="bar">
                  {Array.from({ length: r.n_ingredients ?? r.matched }).map((_, i) => (
                    <i key={i} className={i < r.matched ? "f" : ""} />
                  ))}
                </span>

                {r.missing > 0 && r.missing_names.length > 0 && (
                  <p className="need">
                    Need: <b>{r.missing_names.slice(0, 4).join(", ")}</b>
                    {r.missing_names.length > 4 ? "…" : ""}
                  </p>
                )}

                <div className="meta">
                  {r.avg_rating != null && (
                    <span className="rate">{r.avg_rating.toFixed(1)}</span>
                  )}
                  <span>{humanTime(r.minutes)}</span>
                  <span>{r.n_ingredients ?? "—"} ing</span>
                  {r.calories != null && (
                    <span style={{ marginLeft: "auto" }}>
                      {Math.round(r.calories)} kcal
                    </span>
                  )}
                </div>
              </article>
            ))}
          </div>
        ) : items.length > 0 ? (
          <div className="empty">
            <h2>No matches</h2>
            <p>Add another ingredient, or allow a few more items to buy.</p>
          </div>
        ) : null}
      </div>
    </>
  );
}
