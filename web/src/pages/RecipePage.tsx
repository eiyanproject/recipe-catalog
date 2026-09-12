import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import Card, { humanTime, stars } from "../components/Card";
import { api, type RecipeCard, type RecipeDetail } from "../lib/api";

export default function RecipePage() {
  const { id } = useParams();
  const [r, setR] = useState<RecipeDetail | null>(null);
  const [similar, setSimilar] = useState<RecipeCard[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    setR(null);
    setError(null);
    window.scrollTo(0, 0);
    api.recipe(Number(id)).then(setR).catch((e) => setError(String(e.message ?? e)));
    api.similar(Number(id)).then((d) => setSimilar(d.results)).catch(() => setSimilar([]));
  }, [id]);

  if (error) {
    return (
      <div className="empty">
        <h2>Recipe not found</h2>
        <p>
          <Link to="/" style={{ textDecoration: "underline" }}>
            Back to search
          </Link>
        </p>
      </div>
    );
  }
  if (!r) return <div className="detail"><div className="skel" style={{ height: 320 }} /></div>;

  const n = r.nutrition;

  return (
    <article className="detail">
      <h1>{r.title}</h1>
      {r.description && <p className="lede">{r.description}</p>}

      <div className="statline">
        {r.avg_rating != null && (
          <span className="pill">
            <span className="stars">{stars(r.avg_rating)}</span> {r.avg_rating.toFixed(1)}
            {r.review_count > 0 && ` · ${r.review_count.toLocaleString()} reviews`}
          </span>
        )}
        {r.minutes != null && <span className="pill">{humanTime(r.minutes)}</span>}
        <span className="pill">{r.ingredients.length} ingredients</span>
        <span className="pill">{r.instructions.length} steps</span>
        {n?.calories != null && <span className="pill">{Math.round(n.calories)} cal</span>}
      </div>

      <section className="panel">
        <h2>Ingredients</h2>
        <ul className="ings">
          {r.ingredients.map((i) => (
            <li key={i.position} style={{ textTransform: "capitalize" }}>
              {i.qty ? <b>{formatQty(i.qty)} {i.unit ?? ""} </b> : null}
              {i.raw_text}
            </li>
          ))}
        </ul>
      </section>

      <section className="panel">
        <h2>Method</h2>
        <ol className="steps">
          {r.instructions.map((s, i) => (
            <li key={i}>{capitalize(s)}</li>
          ))}
        </ol>
      </section>

      {n && n.calories != null && (
        <section className="panel">
          <h2>Nutrition per serving</h2>
          <div className="nutri">
            <div><b>{Math.round(n.calories)}</b><span>Calories</span></div>
            {pdv("Fat", n.total_fat_pdv)}
            {pdv("Sat fat", n.sat_fat_pdv)}
            {pdv("Carbs", n.carbs_pdv)}
            {pdv("Sugar", n.sugar_pdv)}
            {pdv("Protein", n.protein_pdv)}
            {pdv("Sodium", n.sodium_pdv)}
          </div>
          <p className="hint">
            All values except calories are percent of daily value, as supplied by the
            source dataset.
          </p>
        </section>
      )}

      {r.reviews.length > 0 && (
        <section className="panel">
          <h2>What people said</h2>
          {r.reviews.map((rev, i) => (
            <div className="review" key={i}>
              <span className="stars">{stars(rev.rating)}</span>
              {rev.date && <span className="count"> · {rev.date}</span>}
              {rev.review && <p>{rev.review}</p>}
            </div>
          ))}
        </section>
      )}

      {similar.length > 0 && (
        <section style={{ marginTop: 30 }}>
          <h2 style={{ fontSize: 12, textTransform: "uppercase", letterSpacing: "0.09em", color: "var(--muted)" }}>
            Similar ingredients
          </h2>
          <div className="grid">
            {similar.map((s) => (
              <Card key={s.id} r={{ ...s, tags: [], description: null, n_steps: null, calories: null, n_ingredients: null }} />
            ))}
          </div>
        </section>
      )}

      <footer className="foot">
        {r.attribution}{" "}
        {r.source_url && (
          <a href={r.source_url} target="_blank" rel="noopener noreferrer">
            View the original recipe
          </a>
        )}
      </footer>
    </article>
  );
}

function pdv(label: string, v: number | null) {
  if (v == null) return null;
  return (
    <div key={label}>
      <b>{Math.round(v)}%</b>
      <span>{label}</span>
    </div>
  );
}

function formatQty(q: number): string {
  const rounded = Math.round(q * 100) / 100;
  return Number.isInteger(rounded) ? String(rounded) : String(rounded);
}

function capitalize(s: string): string {
  return s.charAt(0).toUpperCase() + s.slice(1);
}
