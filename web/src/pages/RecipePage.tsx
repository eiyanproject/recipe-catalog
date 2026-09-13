import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { IconBack } from "../components/Icons";
import TopBar from "../components/TopBar";
import { api, type RecipeCard, type RecipeDetail } from "../lib/api";
import type { Theme } from "../lib/theme";

function humanTime(min: number | null): string {
  if (min == null) return "—";
  if (min < 60) return `${min} min`;
  const h = Math.floor(min / 60);
  const m = min % 60;
  return m ? `${h}h ${m}m` : `${h}h`;
}

const PDV: [string, keyof NonNullable<RecipeDetail["nutrition"]>][] = [
  ["Sugar", "sugar_pdv"],
  ["Sat fat", "sat_fat_pdv"],
  ["Total fat", "total_fat_pdv"],
  ["Sodium", "sodium_pdv"],
  ["Carbs", "carbs_pdv"],
  ["Protein", "protein_pdv"],
];

export default function RecipePage({
  theme,
  onTheme,
  onBack,
}: {
  theme: Theme;
  onTheme: () => void;
  onBack: () => void;
}) {
  const { id } = useParams();
  const nav = useNavigate();
  const [r, setR] = useState<RecipeDetail | null>(null);
  const [similar, setSimilar] = useState<RecipeCard[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    setR(null);
    setError(null);
    window.scrollTo(0, 0);
    api.recipe(Number(id)).then(setR).catch((e) => setError(String(e.message ?? e)));
    api
      .similar(Number(id))
      .then((d) => setSimilar(d.results))
      .catch(() => setSimilar([]));
  }, [id]);

  const bar = (
    <TopBar
      theme={theme}
      onTheme={onTheme}
      status={r ? [`RECIPE ${r.external_id}`, `SOURCE ${r.source.toUpperCase()}`] : []}
    >
      <button
        className="tog"
        onClick={onBack}
        style={{ border: 0, background: "transparent", padding: 0, color: "var(--mut)" }}
      >
        <IconBack />
        Back to results
      </button>
    </TopBar>
  );

  if (error) {
    return (
      <>
        {bar}
        <div className="content">
          <div className="empty">
            <h2>Recipe not found</h2>
            <p>
              <Link to="/" style={{ textDecoration: "underline" }}>
                Back to search
              </Link>
            </p>
          </div>
        </div>
      </>
    );
  }

  if (!r) {
    return (
      <>
        {bar}
        <div className="content">
          <div className="skel" style={{ height: 320 }} />
        </div>
      </>
    );
  }

  const n = r.nutrition;
  const hasQty = r.ingredients.some((i) => i.qty != null);

  return (
    <>
      {bar}
      <div className="content">
        <article className="detail">
          <div>
            <h1>{r.title}</h1>
            {r.description && <p className="lede">{r.description}</p>}
          </div>

          <div className="strip">
            {r.avg_rating != null && (
              <div className="cell">
                <span className="lbl">Rating</span>
                <span className="v">{r.avg_rating.toFixed(1)}</span>
                <span className="meter" style={{ width: 76 }}>
                  <i style={{ width: `${(r.avg_rating / 5) * 100}%` }} />
                </span>
              </div>
            )}
            <div className="cell">
              <span className="lbl">Reviews</span>
              <span className="v">{r.review_count.toLocaleString()}</span>
            </div>
            <div className="cell">
              <span className="lbl">Time</span>
              <span className="v">{humanTime(r.minutes)}</span>
            </div>
            <div className="cell">
              <span className="lbl">Ingredients</span>
              <span className="v">{r.ingredients.length}</span>
            </div>
            <div className="cell">
              <span className="lbl">Steps</span>
              <span className="v">{r.instructions.length}</span>
            </div>
            {n?.calories != null && (
              <div className="cell">
                <span className="lbl">Calories</span>
                <span className="v">{Math.round(n.calories)}</span>
              </div>
            )}
            {r.tags.length > 0 && (
              <div className="cell" style={{ flex: 1, justifyContent: "center" }}>
                <span className="lbl">Tags</span>
                <span style={{ fontSize: 12.5, color: "var(--mut)" }}>
                  {r.tags.slice(0, 6).map((t) => t.replace(/-/g, " ")).join(" · ")}
                </span>
              </div>
            )}
          </div>

          <div className="two">
            <div className="stack">
              <section className="panel">
                <div className="phead">
                  <h2>Ingredients</h2>
                  {!hasQty && <span className="lbl">no quantities in source</span>}
                </div>
                <div className="ings">
                  {r.ingredients.map((i) => (
                    <div className="ing" key={i.position}>
                      <span className="k" />
                      <span>
                        {i.qty != null && (
                          <b className="num" style={{ fontWeight: 600 }}>
                            {i.qty} {i.unit ?? ""}{" "}
                          </b>
                        )}
                        {i.raw_text}
                      </span>
                    </div>
                  ))}
                </div>
              </section>

              <section className="panel">
                <div className="phead">
                  <h2>Method</h2>
                  <span className="lbl">{r.instructions.length} steps</span>
                </div>
                <ol className="steps">
                  {r.instructions.map((s, i) => (
                    <li className="step" key={i}>
                      <span className="sn">{String(i + 1).padStart(2, "0")}</span>
                      <span className="sx">{s.charAt(0).toUpperCase() + s.slice(1)}</span>
                    </li>
                  ))}
                </ol>
              </section>
            </div>

            <div className="stack">
              {n?.calories != null && (
                <section className="panel">
                  <div className="phead">
                    <h2>Nutrition</h2>
                    <span className="lbl">per serving</span>
                  </div>
                  <div className="nut">
                    <div className="cal">
                      <span className="v">{Math.round(n.calories)}</span>
                      <span className="lbl">kcal</span>
                    </div>
                    {PDV.map(([label, key]) => {
                      const v = n[key] as number | null;
                      if (v == null) return null;
                      return (
                        <div className="nrow" key={label}>
                          <span className="t">{label}</span>
                          <span className="track">
                            <i style={{ width: `${Math.min(100, v)}%` }} />
                          </span>
                          <span className="num right" style={{ fontSize: 11.5 }}>
                            {Math.round(v)}%
                          </span>
                        </div>
                      );
                    })}
                    <p
                      className="lbl"
                      style={{ margin: "4px 0 0", lineHeight: 1.6, letterSpacing: ".04em" }}
                    >
                      Percent of daily value, as supplied by the source dataset.
                    </p>
                  </div>
                </section>
              )}

              {r.reviews.length > 0 && (
                <section className="panel">
                  <div className="phead">
                    <h2>What people said</h2>
                    <span className="lbl">{r.review_count.toLocaleString()} total</span>
                  </div>
                  <div className="rev">
                    {r.reviews.map((rev, i) => (
                      <div className="r" key={i}>
                        <div className="rh">
                          <span className="rs">{rev.rating?.toFixed(1) ?? "—"}</span>
                          {rev.date && <span className="rdate">{rev.date}</span>}
                        </div>
                        {rev.review && <p className="rtext">{rev.review}</p>}
                      </div>
                    ))}
                  </div>
                </section>
              )}

              {similar.length > 0 && (
                <section className="panel">
                  <div className="phead">
                    <h2>Shares ingredients</h2>
                  </div>
                  <div className="rev">
                    {similar.slice(0, 6).map((s) => (
                      <div
                        className="r"
                        key={s.id}
                        style={{ cursor: "pointer" }}
                        onClick={() => nav(`/recipe/${s.id}`)}
                      >
                        <p className="rt">{s.title}</p>
                        <span className="lbl">
                          {humanTime(s.minutes)}
                          {s.avg_rating != null && ` · ${s.avg_rating.toFixed(1)}`}
                        </span>
                      </div>
                    ))}
                  </div>
                </section>
              )}
            </div>
          </div>

          <p className="foot">
            {r.attribution}{" "}
            {r.source_url && (
              <a href={r.source_url} target="_blank" rel="noopener noreferrer">
                View the original
              </a>
            )}
            <br />
            Stored locally; nothing about this query left the machine.
          </p>
        </article>
      </div>
    </>
  );
}
