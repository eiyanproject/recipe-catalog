import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { IconSearch } from "../components/Icons";
import TopBar from "../components/TopBar";
import { api, type Facets, type SearchResponse } from "../lib/api";
import type { Theme } from "../lib/theme";

const SORTS: [string, string][] = [
  ["relevance", "Best match"],
  ["rating", "Top rated"],
  ["popular", "Most reviewed"],
  ["quickest", "Quickest"],
];

const PAGE = 24;

function humanTime(min: number | null): string {
  if (min == null) return "—";
  if (min < 60) return `${min} min`;
  const h = Math.floor(min / 60);
  const m = min % 60;
  return m ? `${h}h ${m}m` : `${h}h`;
}

export default function SearchPage({
  theme,
  onTheme,
}: {
  theme: Theme;
  onTheme: () => void;
}) {
  const [params, setParams] = useSearchParams();
  const nav = useNavigate();
  const [facets, setFacets] = useState<Facets | null>(null);
  const [data, setData] = useState<SearchResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const q = params.get("q") ?? "";
  const sort = params.get("sort") ?? "relevance";
  const offset = Number(params.get("offset") ?? 0);
  const maxMinutes = params.get("max_minutes") ?? "";
  const tags = params.getAll("tag");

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
    let dead = false;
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
      .then((r) => !dead && setData(r))
      .catch((e) => !dead && setError(String(e.message ?? e)))
      .finally(() => !dead && setLoading(false));
    return () => {
      dead = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params.toString()]);

  const toggleTag = (t: string) =>
    patch({ tag: tags.includes(t) ? tags.filter((x) => x !== t) : [...tags, t] });

  const page = Math.floor(offset / PAGE) + 1;
  const pages = data ? Math.max(1, Math.ceil(Math.min(data.total, 10000) / PAGE)) : 1;

  const kpis = facets
    ? [
        ["Recipes", facets.total_recipes],
        ["Ingredients", facets.total_ingredients],
        ["Reviews", facets.total_reviews],
        ["Tags", facets.total_tags],
      ]
    : [];

  return (
    <>
      <TopBar
        theme={theme}
        onTheme={onTheme}
        status={["INDEX ONLINE", "POSTGRES 16"]}
        live
      >
        <div className="pill">
          <IconSearch s={16} />
          <input
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Search titles, ingredients, cuisines"
            aria-label="Search recipes"
            autoFocus
          />
          <span className="kbd">/</span>
        </div>
      </TopBar>

      <div className="content">
        <div className="headrow">
          <div>
            <h1>Browse the index</h1>
            <p className="sub">Every recipe local. No query leaves this machine.</p>
          </div>
          <div className="seg">
            {SORTS.map(([v, l]) => (
              <button
                key={v}
                className={sort === v ? "on" : ""}
                onClick={() => patch({ sort: v })}
              >
                {l}
              </button>
            ))}
          </div>
        </div>

        {kpis.length > 0 && (
          <div className="kpis">
            {kpis.map(([label, n]) => (
              <div className="kpi" key={label as string}>
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                  }}
                >
                  <span className="lbl">{label}</span>
                  <span className="tick">
                    {[5, 9, 6, 13].map((h, i) => (
                      <i key={i} style={{ height: h }} />
                    ))}
                  </span>
                </div>
                <span className="n">{(n as number).toLocaleString()}</span>
              </div>
            ))}
          </div>
        )}

        <div className="body">
          <section className="panel">
            <div className="phead">
              <div>
                <h2>Results</h2>
                <span className="lbl">
                  {loading
                    ? "searching…"
                    : data
                      ? `${data.total.toLocaleString()} matched · ${data.took_ms} ms${
                          data.truncated ? " · ranked on top 2,000" : ""
                        }`
                      : ""}
                </span>
              </div>
              <span className="lbl">
                page {page.toLocaleString()} / {pages.toLocaleString()}
              </span>
            </div>

            <div className="rowhead">
              <span className="lbl">Recipe</span>
              <span className="lbl">Rating</span>
              <span className="lbl">Time</span>
              <span className="lbl">Ing</span>
              <span className="lbl right">Kcal</span>
            </div>

            {error && <div className="banner">Could not load results: {error}</div>}

            {loading ? (
              <div style={{ padding: 18, display: "grid", gap: 10 }}>
                {Array.from({ length: 6 }).map((_, i) => (
                  <div className="skel" key={i} style={{ height: 52 }} />
                ))}
              </div>
            ) : data && data.results.length > 0 ? (
              data.results.map((r) => (
                <div
                  className="row"
                  key={r.id}
                  onClick={() => nav(`/recipe/${r.id}`)}
                  role="link"
                  tabIndex={0}
                  onKeyDown={(e) => e.key === "Enter" && nav(`/recipe/${r.id}`)}
                >
                  <div style={{ minWidth: 0 }}>
                    <p className="rt">{r.title}</p>
                    {r.description && <p className="rd">{r.description}</p>}
                  </div>
                  <div className="hide-sm">
                    {r.avg_rating != null ? (
                      <>
                        <span className="num">{r.avg_rating.toFixed(1)}</span>{" "}
                        <span className="num" style={{ color: "var(--dim)", fontSize: 11 }}>
                          ({r.review_count.toLocaleString()})
                        </span>
                        <span className="meter">
                          <i style={{ width: `${(r.avg_rating / 5) * 100}%` }} />
                        </span>
                      </>
                    ) : (
                      <span className="num" style={{ color: "var(--dim)" }}>—</span>
                    )}
                  </div>
                  <span className="num">{humanTime(r.minutes)}</span>
                  <span className="num hide-sm">{r.n_ingredients ?? "—"}</span>
                  <span className="num right hide-sm">
                    {r.calories != null ? Math.round(r.calories) : "—"}
                  </span>
                </div>
              ))
            ) : (
              <div className="empty">
                <h2>Nothing matched</h2>
                <p>Try fewer filters, or a broader term.</p>
              </div>
            )}

            {data && data.total > PAGE && (
              <div className="pager">
                <button
                  className="btn"
                  disabled={offset === 0}
                  onClick={() =>
                    patch({ offset: String(Math.max(0, offset - PAGE)) }, true)
                  }
                >
                  ← Prev
                </button>
                <span className="lbl">
                  {page.toLocaleString()} / {pages.toLocaleString()}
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

          <aside className="panel">
            <div className="phead">
              <h2>Filters</h2>
              <span className="lbl">{tags.length} on</span>
            </div>

            {facets && (
              <>
                <FacetList
                  title="Cuisine"
                  items={facets.cuisines}
                  active={tags}
                  onToggle={toggleTag}
                />
                <FacetList
                  title="Course"
                  items={facets.courses}
                  active={tags}
                  onToggle={toggleTag}
                />
                <div className="fgroup">
                  <div className="lbl" style={{ marginBottom: 9 }}>
                    Attributes
                  </div>
                  <div className="chips">
                    {facets.tags.slice(0, 12).map((t) => (
                      <button
                        key={t.value}
                        className={"chip" + (tags.includes(t.value) ? " on" : "")}
                        onClick={() => toggleTag(t.value)}
                      >
                        {t.value.replace(/-/g, " ")}
                      </button>
                    ))}
                  </div>
                </div>
                <div className="fgroup">
                  <div className="lbl" style={{ marginBottom: 9 }}>
                    Max time
                  </div>
                  <div className="seg">
                    {[
                      ["", "Any"],
                      ["15", "15m"],
                      ["30", "30m"],
                      ["60", "1h"],
                    ].map(([v, l]) => (
                      <button
                        key={l}
                        className={maxMinutes === v ? "on" : ""}
                        onClick={() => patch({ max_minutes: v || null })}
                      >
                        {l}
                      </button>
                    ))}
                  </div>
                </div>
              </>
            )}
          </aside>
        </div>
      </div>
    </>
  );
}

function FacetList({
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
    <div className="fgroup">
      <div className="lbl" style={{ marginBottom: 8 }}>
        {title}
      </div>
      <div className="flist">
        {items.map((it) => {
          const on = active.includes(it.value);
          return (
            <label className={"frow" + (on ? " on" : "")} key={it.value}>
              <input type="checkbox" checked={on} onChange={() => onToggle(it.value)} />
              <span className="box" />
              <span className="fname">{it.value.replace(/-/g, " ")}</span>
              <span className="fn">{it.count.toLocaleString()}</span>
            </label>
          );
        })}
      </div>
    </div>
  );
}
