// Top navigation bar with DuelForces logo, mobile menu, and cold-start indicator.

import { useState } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import Logo from "./Logo";

export default function Navbar() {
  const { user, logout, slowWakeup } = useAuth();
  const [menuOpen, setMenuOpen] = useState(false);
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  const navLinkClass = ({ isActive }) =>
    `px-3 py-1.5 rounded-md text-sm font-medium transition ${
      isActive ? "bg-sky-500/15 text-sky-400" : "text-slate-300 hover:text-white hover:bg-slate-800/70"
    }`;

  return (
    <header className="sticky top-0 z-30 border-b border-slate-800 bg-slate-950/90 backdrop-blur">
      {slowWakeup && (
        <div className="bg-sky-500/15 border-b border-sky-500/30 px-4 py-1.5 text-center text-xs text-sky-300">
          Waking up the backend server... first request on free hosting can take a few seconds.
        </div>
      )}
      <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3">
        <Link to={user ? "/arena" : "/"} className="flex items-center">
          <Logo size={32} />
        </Link>

        {/* Desktop links */}
        <nav className="hidden items-center gap-1 md:flex">
          {user ? (
            <>
              <NavLink to="/arena" className={navLinkClass}>
                Arena
              </NavLink>
              <NavLink to="/leaderboards" className={navLinkClass}>
                Leaderboards
              </NavLink>
              <NavLink to={`/u/${user.username}`} className={navLinkClass}>
                Profile
              </NavLink>
              <NavLink to="/settings" className={navLinkClass}>
                Settings
              </NavLink>
              {user.is_admin && (
                <NavLink to="/admin" className={navLinkClass}>
                  Admin
                </NavLink>
              )}
              <button
                onClick={handleLogout}
                className="ml-2 rounded-lg border border-slate-700 px-3 py-1.5 text-sm text-slate-300 hover:border-slate-500 hover:text-white"
              >
                Logout
              </button>
            </>
          ) : (
            <>
              <Link
                to="/login"
                className="rounded-lg px-3.5 py-1.5 text-sm font-medium text-slate-300 hover:text-white"
              >
                Login
              </Link>
              <Link
                to="/signup"
                className="rounded-lg bg-sky-500 px-3.5 py-1.5 text-sm font-semibold text-slate-950 hover:bg-sky-400"
              >
                Sign Up
              </Link>
            </>
          )}
        </nav>

        {/* Mobile menu toggle */}
        <button
          onClick={() => setMenuOpen((o) => !o)}
          className="rounded-md p-2 text-slate-300 hover:bg-slate-800 md:hidden"
          aria-label="Toggle menu"
        >
          <svg className="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            {menuOpen ? <path d="M6 18L18 6M6 6l12 12" /> : <path d="M4 6h16M4 12h16M4 18h16" />}
          </svg>
        </button>
      </div>

      {/* Mobile menu */}
      {menuOpen && (
        <div className="border-t border-slate-800 bg-slate-950 px-4 py-3 md:hidden">
          <div className="flex flex-col gap-2">
            {user ? (
              <>
                <NavLink to="/arena" onClick={() => setMenuOpen(false)} className={navLinkClass}>
                  Arena
                </NavLink>
                <NavLink to="/leaderboards" onClick={() => setMenuOpen(false)} className={navLinkClass}>
                  Leaderboards
                </NavLink>
                <NavLink to={`/u/${user.username}`} onClick={() => setMenuOpen(false)} className={navLinkClass}>
                  Profile
                </NavLink>
                <NavLink to="/settings" onClick={() => setMenuOpen(false)} className={navLinkClass}>
                  Settings
                </NavLink>
                {user.is_admin && (
                  <NavLink to="/admin" onClick={() => setMenuOpen(false)} className={navLinkClass}>
                    Admin
                  </NavLink>
                )}
                <button
                  onClick={() => {
                    setMenuOpen(false);
                    handleLogout();
                  }}
                  className="mt-1 rounded-lg border border-slate-700 px-3 py-2 text-left text-sm text-slate-300"
                >
                  Logout
                </button>
              </>
            ) : (
              <>
                <Link to="/login" onClick={() => setMenuOpen(false)} className="px-3 py-2 text-sm text-slate-300">
                  Login
                </Link>
                <Link
                  to="/signup"
                  onClick={() => setMenuOpen(false)}
                  className="rounded-lg bg-sky-500 px-3 py-2 text-center text-sm font-semibold text-slate-950"
                >
                  Sign Up
                </Link>
              </>
            )}
          </div>
        </div>
      )}
    </header>
  );
}
