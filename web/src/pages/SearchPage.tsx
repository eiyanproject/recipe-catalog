import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import Card from "../components/Card";
import { api, type Facets, type SearchResponse } from "../lib/api";

const SORTS = [
  ["relevance", "Best match"],
  ["rating", "Highest rated"],
  ["popular", "Most reviewed"],
  ["quickest", "Quickest"],
  ["fewest_ingredients", "Fewest ingredients"],
  ["newest", "Newest"],
];

const PAGE = 24;

export default function SearchPage() {
  const [params, setParams] = useSearchParams();
  const [facets, setFacets] = useState<Facets | null>(null);
  const [data, setData] = useState<SearchResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const q = params.get("q") ?? "";
  const sort = params.get("sort") ?? "relevance";
  const offset = Number(params.get("offset") ?? 0);
  const maxMinutes = params.get("max_minutes") ?? "";
  const tags = params.getAll("tag");

  // Local mirror so typing stays responsive while the URL debounces behind it.
  const [text, setText] = useState(q);
  useEffect(() => setText(q), [q]);

  useEffect(() => {
    api.facets().then(setFacets).catch(() => setFacets(null));
  }, []);

  const patch = useCallback(
    (next: Record<string, string | string[] | null>, keepOffset = false) => {
      const p = new URLSearchParams(params);
      for (const [k, v] of Object.entries(next)) {
        p.delete(k);
        if (Array.isArray(v)) v.forEach((x) => p.append(k, x));
        else if (v) p.set(k, v);
      }
      if (!keepOffset) p.delete("offset");
      setParams(p, { replace: true });
    },
    [params, setParams]
  );

  const timer = useRef<number | undefined>(undefined);
  useEffect(() => {
    if (text === q) return;
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => patch({ q: text || null }), 280);
    return () => window.clearTimeout(timer.current);
  }, [text, q, patch]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    api
      .search({
        q: q || undefined,
        sort,
        limit: PAGE,
        offset,
        tags: tags.length ? tags : undefined,
        max_minutes: maxMinutes || undefined,
      })
      .then((r) => !cancelled && setData(r))
      .catch((e) => !cancelled && setError(String(e.message ?? e)))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q, sort, offset, maxMinutes, params.toString()]);

  const toggleTag = (t: string) => {
    const next = tags.includes(t) ? tags.filter((x) => x !== t) : [...tags, t];
    patch({ tag: next });
  };

  const page = Math.floor(offset / PAGE) + 1;
  const pages = data ? Math.max(1, Math.ceil(Math.min(data.total, 10000) / PAGE)) : 1;

  return (
    <div className="cols">
      <aside className="side">
        {facets && (
          <>
            <FacetGroup
              title="Cuisine"
              items={facets.cuisines}
              active={tags}
              onToggle={toggleTag}
            />
            <FacetGroup
              title="Course"
              items={facets.courses}
              active={tags}
              onToggle={toggleTag}
            />
            <FacetGroup
              title="Attributes"
              items={facets.tags}
              active={tags}
              onToggle={toggleTag}
            />
            <div className="facet">
              <h3>Max time</h3>
              <select
                className="field"
                value={maxMinutes}
                onChange={(e) => patch({ max_minutes: e.target.value || null })}
              >
                <option value="">Any</option>
                <option value="15">15 min</option>
                <option value="30">30 min</option>
                <option value="60">1 hour</option>
                <option value="120">2 hours</option>
              </select>
            </div>
          </>
        )}
      </aside>

      <section>
        <input
          className="field"
          style={{ marginBottom: 16, fontSize: 16, padding: "13px 16px" }}
          placeholder="Search recipes, ingredients, cuisines…"
          value={text}
          onChange={(e) => setText(e.target.value)}
          autoFocus
        />

        <div className="bar">
          <div className="count">
            {loading
              ? "Searching…"
              : data
                ? `${data.total.toLocaleString()} recipes · ${data.took_ms} ms`
                : ""}
          </div>
          <select
            className="field"
            style={{ width: "auto" }}
            value={sort}
            onChange={(e) => patch({ sort: e.target.value })}
          >
            {SORTS.map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        </div>

        {tags.length > 0 && (
          <div style={{ display: "flex", gap: 7, flexWrap: "wrap", marginBottom: 15 }}>
            {tags.map((t) => (
              <span className="tok" key={t}>
                {t.replace(/-/g, " ")}
                <button onClick={() => toggleTag(t)} aria-label={`Remove ${t}`}>
                  ×
                </button>
              </span>
            ))}
          </div>
        )}

        {error && <div className="banner">Could not load results: {error}</div>}

        {loading ? (
          <div className="grid">
            {Array.from({ length: 9 }).map((_, i) => (
              <div className="skel" key={i} />
            ))}
          </div>
        ) : data && data.results.length > 0 ? (
          <div className="grid">
            {data.results.map((r) => (
              <Card key={r.id} r={r} />
            ))}
          </div>
        ) : (
          <div className="empty">
            <h2>Nothing matched</h2>
            <p>Try fewer filters, or a broader search term.</p>
          </div>
        )}

        {data && data.total > PAGE && (
          <div className="pager">
            <button
              className="btn"
              disabled={offset === 0}
              onClick={() => patch({ offset: String(Math.max(0, offset - PAGE)) }, true)}
            >
              ← Previous
            </button>
            <span className="count">
              Page {page} of {pages.toLocaleString()}
            </span>
            <button
              className="btn"
              disabled={page >= pages}
              onClick={() => patch({ offset: String(offset + PAGE) }, true)}
            >
              Next →
            </button>
          </div>
        )}
      </section>
    </div>
  );
}

function FacetGroup({
  title,
  items,
  active,
  onToggle,
}: {
  title: string;
  items: { value: string; count: number }[];
  active: string[];
  onToggle: (v: string) => void;
}) {
  if (!items.length) return null;
  return (
    <div className="facet">
      <h3>{title}</h3>
      <div className="facet-list">
        {items.map((it) => (
          <label className="chk" key={it.value}>
            <input
              type="checkbox"
              checked={active.includes(it.value)}
              onChange={() => onToggle(it.value)}
            />
            <span style={{ textTransform: "capitalize" }}>
              {it.value.replace(/-/g, " ")}
            </span>
            <span className="n">{it.count.toLocaleString()}</span>
          </label>
        ))}
      </div>
    </div>
  );
}
