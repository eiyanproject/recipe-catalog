import { NavLink, Route, Routes, useNavigate } from "react-router-dom";
import {
  IconBasket,
  IconLayers,
  IconMoon,
  IconPot,
  IconSearch,
  IconSun,
} from "./components/Icons";
import { useTheme } from "./lib/theme";
import PantryPage from "./pages/PantryPage";
import RecipePage from "./pages/RecipePage";
import SearchPage from "./pages/SearchPage";
import SourcesPage from "./pages/SourcesPage";

export default function App() {
  const [theme, toggle] = useTheme();
  const nav = useNavigate();

  const cls = ({ isActive }: { isActive: boolean }, mg = false) =>
    "nav" + (isActive ? " on" : "") + (isActive && mg ? " mg" : "");

  return (
    <div className="shell">
      <aside className="rail">
        <div className="mark" title="Recipe Catalog">
          <IconPot />
        </div>
        <NavLink to="/" className={(s) => cls(s)} title="Search" end>
          <IconSearch />
        </NavLink>
        <NavLink to="/pantry" className={(s) => cls(s, true)} title="Pantry">
          <IconBasket />
        </NavLink>
        <NavLink to="/sources" className={(s) => cls(s)} title="Sources">
          <IconLayers />
        </NavLink>
        <div className="spacer" />
        <button
          className="nav"
          onClick={toggle}
          title={theme === "dark" ? "Switch to light" : "Switch to dark"}
          aria-label="Toggle colour theme"
        >
          {theme === "dark" ? <IconSun /> : <IconMoon />}
        </button>
      </aside>

      <div className="col">
        <Routes>
          <Route path="/" element={<SearchPage theme={theme} onTheme={toggle} />} />
          <Route
            path="/pantry"
            element={<PantryPage theme={theme} onTheme={toggle} />}
          />
          <Route
            path="/sources"
            element={<SourcesPage theme={theme} onTheme={toggle} />}
          />
          <Route
            path="/recipe/:id"
            element={
              <RecipePage theme={theme} onTheme={toggle} onBack={() => nav(-1)} />
            }
          />
        </Routes>
      </div>
    </div>
  );
}
