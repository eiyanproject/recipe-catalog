import { Link } from "react-router-dom";
import type { PantryCard, RecipeCard } from "../lib/api";

export function stars(rating: number | null): string {
  if (rating == null) return "";
  const full = Math.round(rating);
  return "★".repeat(full) + "☆".repeat(Math.max(0, 5 - full));
}

export function humanTime(min: number | null): string | null {
  if (min == null) return null;
  if (min < 60) return `${min} min`;
  const h = Math.floor(min / 60);
  const m = min % 60;
  if (h < 24) return m ? `${h}h ${m}m` : `${h}h`;
  return `${Math.round(h / 24)}d`;
}

interface Props {
  r: RecipeCard | PantryCard;
}

export default function Card({ r }: Props) {
  const p = r as PantryCard;
  const isPantry = typeof p.missing === "number";
  const time = humanTime(r.minutes);

  return (
    <Link to={`/recipe/${r.id}`} className="card">
      <h3>{r.title}</h3>

      {isPantry ? (
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
          {p.missing === 0 ? (
            <span className="pill ok">You have everything</span>
          ) : (
            <span className="pill warn">
              {p.missing} more {p.missing === 1 ? "item" : "items"}
            </span>
          )}
          <span className="pill">{p.matched} matched</span>
        </div>
      ) : (
        r.description && <p>{r.description}</p>
      )}

      {isPantry && p.missing > 0 && p.missing_names.length > 0 && (
        <p style={{ fontSize: 12.5 }}>
          Need: {p.missing_names.slice(0, 5).join(", ")}
          {p.missing_names.length > 5 ? "…" : ""}
        </p>
      )}

      <div className="meta">
        {r.avg_rating != null && (
          <span>
            <span className="stars">{stars(r.avg_rating)}</span>{" "}
            {r.avg_rating.toFixed(1)}
            {r.review_count > 0 && ` (${r.review_count})`}
          </span>
        )}
        {time && <span>{time}</span>}
        {r.n_ingredients != null && <span>{r.n_ingredients} ingredients</span>}
        {r.calories != null && <span>{Math.round(r.calories)} cal</span>}
      </div>
    </Link>
  );
}
