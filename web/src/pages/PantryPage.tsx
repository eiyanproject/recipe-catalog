import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import Card from "../components/Card";
import { api, type PantryResponse } from "../lib/api";

const SUGGEST = [
  "chicken", "eggs", "rice", "onion", "garlic", "tomato", "potato",
  "cheese", "butter", "flour", "milk", "spinach", "beef", "pasta",
];

export default function PantryPage() {
  const [params, setParams] = useSearchParams();
  const [items, setItems] = useState<string[]>(params.getAll("have"));
  const [draft, setDraft] = useState("");
  const [maxMissing, setMaxMissing] = useState(Number(params.get("max_missing") ?? 3));
  const [data, setData] = useState<PantryResponse | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const p = new URLSearchParams();
    items.forEach((i) => p.append("have", i));
    p.set("max_missing", String(maxMissing));
    setParams(p, { replace: true });

    if (items.length === 0) {
      setData(null);
      return;
    }
    let cancelled = false;
    setLoading(true);
    api
      .pantry({ have: items, max_missing: maxMissing, min_matched: 2, limit: 36 })
      .then((r) => !cancelled && setData(r))
      .catch(() => !cancelled && setData(null))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [items.join("|"), maxMissing]);

  const add = (raw: string) => {
    const v = raw.trim().toLowerCase();
    if (v && !items.includes(v)) setItems([...items, v]);
    setDraft("");
  };

  return (
    <div>
      <h1 style={{ fontSize: 26, letterSpacing: "-0.025em", margin: "6px 0 8px" }}>
        What can I cook tonight?
      </h1>
      <p className="hint" style={{ marginBottom: 18, maxWidth: 620 }}>
        List what you have. Results are ranked by how few extra items you would need
        to buy. Staples like salt, water and oil are assumed and ignored.
      </p>

      <div className="tagbox">
        {items.map((i) => (
          <span className="tok" key={i}>
            {i}
            <button onClick={() => setItems(items.filter((x) => x !== i))} aria-label={`Remove ${i}`}>
              ×
            </button>
          </span>
        ))}
        <input
          value={draft}
          placeholder={items.length ? "Add another…" : "chicken, rice, spinach…"}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === ",") {
              e.preventDefault();
              add(draft);
            } else if (e.key === "Backspace" && !draft && items.length) {
              setItems(items.slice(0, -1));
            }
          }}
          autoFocus
        />
      </div>

      {items.length === 0 && (
        <div style={{ display: "flex", gap: 7, flexWrap: "wrap", marginTop: 14 }}>
          {SUGGEST.map((s) => (
            <button key={s} className="btn" style={{ padding: "5px 12px", fontSize: 13 }} onClick={() => add(s)}>
              + {s}
            </button>
          ))}
        </div>
      )}

      {items.length > 0 && (
        <div className="controls">
          <label>
            Willing to buy
            <select value={maxMissing} onChange={(e) => setMaxMissing(Number(e.target.value))}>
              <option value={0}>nothing extra</option>
              <option value={1}>1 item</option>
              <option value={2}>2 items</option>
              <option value={3}>3 items</option>
              <option value={5}>5 items</option>
              <option value={8}>8 items</option>
            </select>
          </label>
          {data && (
            <span className="count">
              {data.results.length} matches · {data.took_ms} ms
            </span>
          )}
        </div>
      )}

      {loading ? (
        <div className="grid">
          {Array.from({ length: 6 }).map((_, i) => (
            <div className="skel" key={i} />
          ))}
        </div>
      ) : data && data.results.length > 0 ? (
        <div className="grid">
          {data.results.map((r) => (
            <Card key={r.id} r={r} />
          ))}
        </div>
      ) : items.length > 0 ? (
        <div className="empty">
          <h2>No matches</h2>
          <p>Try adding another ingredient, or allow a few more items to buy.</p>
        </div>
      ) : null}
    </div>
  );
}
