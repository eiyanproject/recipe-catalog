import { useEffect, useState } from "react";
import TopBar from "../components/TopBar";
import { api, type Facets } from "../lib/api";
import type { Theme } from "../lib/theme";

export default function SourcesPage({
  theme,
  onTheme,
}: {
  theme: Theme;
  onTheme: () => void;
}) {
  const [f, setF] = useState<Facets | null>(null);

  useEffect(() => {
    api.facets().then(setF).catch(() => setF(null));
  }, []);

  return (
    <>
      <TopBar theme={theme} onTheme={onTheme} status={["SOURCES"]}>
        <div style={{ flex: 1 }} />
      </TopBar>

      <div className="content">
        <div>
          <h1>Sources</h1>
          <p className="sub">
            Every recipe carries the dataset it came from and that dataset's licence.
            Running with PUBLIC_ONLY restricts every query to sources marked
            reusable — enforced in SQL, not in this UI.
          </p>
        </div>

        {f && (
          <>
            <div className="kpis">
              {[
                ["Recipes", f.total_recipes],
                ["Ingredients", f.total_ingredients],
                ["Reviews", f.total_reviews],
                ["Tags", f.total_tags],
              ].map(([label, n]) => (
                <div className="kpi" key={label as string}>
                  <span className="lbl">{label}</span>
                  <span className="n">{(n as number).toLocaleString()}</span>
                </div>
              ))}
            </div>

            <section className="panel">
              <div className="phead">
                <h2>Ingested datasets</h2>
                <span className="lbl">{f.sources.length} loaded</span>
              </div>
              {f.sources.map((s) => (
                <div className="fgroup" key={s.slug}>
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: 10,
                      flexWrap: "wrap",
                    }}
                  >
                    <span style={{ fontSize: 15, fontWeight: 600 }}>{s.name}</span>
                    <span className={"badge " + (s.commercial_ok ? "ok" : "gap")}>
                      {s.commercial_ok ? "Reusable" : "Not for public use"}
                    </span>
                    <span className="lbl" style={{ marginLeft: "auto" }}>
                      {s.slug}
                    </span>
                  </div>
                  <p className="sub" style={{ marginTop: 8 }}>
                    {s.license}
                  </p>
                  {s.attribution_text && (
                    <p className="need" style={{ marginTop: 6 }}>
                      {s.attribution_text}
                    </p>
                  )}
                  {s.url && (
                    <p style={{ margin: "8px 0 0" }}>
                      <a
                        href={s.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        style={{ fontSize: 12.5, textDecoration: "underline" }}
                      >
                        Dataset page
                      </a>
                    </p>
                  )}
                </div>
              ))}
            </section>
          </>
        )}
      </div>
    </>
  );
}
