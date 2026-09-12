import { NavLink, Route, Routes } from "react-router-dom";
import PantryPage from "./pages/PantryPage";
import RecipePage from "./pages/RecipePage";
import SearchPage from "./pages/SearchPage";

export default function App() {
  const cls = ({ isActive }: { isActive: boolean }) => (isActive ? "on" : "");
  return (
    <>
      <header className="masthead">
        <div className="masthead-in">
          <NavLink to="/" className="brand">
            Recipe<span>Catalog</span>
          </NavLink>
          <nav className="nav">
            <NavLink to="/" className={cls} end>Search</NavLink>
            <NavLink to="/pantry" className={cls}>Pantry</NavLink>
          </nav>
        </div>
      </header>
      <main className="shell">
        <Routes>
          <Route path="/" element={<SearchPage />} />
          <Route path="/pantry" element={<PantryPage />} />
          <Route path="/recipe/:id" element={<RecipePage />} />
        </Routes>
      </main>
    </>
  );
}
