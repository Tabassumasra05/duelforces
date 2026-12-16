// Top navigation bar with DuelForces logo, student search, mobile menu, and cold-start indicator.

import { useEffect, useState } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import Logo from "./Logo";

export default function Navbar() {
  const { user, logout, slowWakeup, mockMode } = useAuth();
  const [menuOpen, setMenuOpen] = useState(false);
  const [searchTerm, setSearchTerm] = useState("");
  const [searchResults, setSearchResults] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [joinCode, setJoinCode] = useState("");
  const navigate = useNavigate();

  const handleQuickJoin = (e) => {
    e.preventDefault();
    const cleaned = joinCode.trim().toUpperCase();
    if (!cleaned) return;
    setJoinCode("");
    navigate(`/room/${cleaned}`);
  };

  // Poll unread notifications every 15 seconds while logged in.
  useEffect(() => {
    if (!user) {
      setUnreadCount(0);
      return;
    }
    let active = true;
    const poll = async () => {
      try {
        const res = await api.get("/api/notifications");
        if (active) setUnreadCount(res.unread_count || 0);
      } catch {
        // Ignore transient poll errors.
      }
    };
    poll();
    const timer = setInterval(poll, 15000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [user]);

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  const handleSearch = async (val) => {
    setSearchTerm(val);
    if (!val.trim()) {
      setSearchResults([]);
      return;
    }
    try {
      const res = await api.get(`/api/users/search?q=${encodeURIComponent(val.trim())}`);
      setSearchResults(res.slice(0, 6));
    } catch {
      setSearchResults([]);
    }
  };

  const navLinkClass = ({ isActive }) =>
    `px-3 py-1.5 rounded-md text-sm font-medium transition ${
      isActive ? "bg-sky-500/15 text-sky-400" : "text-slate-300 hover:text-white hover:bg-slate-800/70"
    }`;

  return (
    <header className="sticky top-0 z-30 border-b border-slate-800 bg-slate-950/90 backdrop-blur">
      {mockMode && (
        <div className="border-b border-amber-500/30 bg-amber-500/15 px-4 py-1 text-center text-xs font-medium text-amber-300">
          MOCK MODE ACTIVE (Simulated Codeforces & LeetCode APIs) —{" "}
          {user && (
            <Link to="/dev/mock" className="underline hover:text-white">
              Open Dev Simulator
            </Link>
          )}
        </div>
      )}
      {slowWakeup && (
        <div className="border-b border-sky-500/30 bg-sky-500/15 px-4 py-1.5 text-center text-xs text-sky-300">
          Waking up the backend server... first request on free hosting can take a few seconds.
        </div>
      )}
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3">
        <Link to="/" className="flex shrink-0 items-center">
          <Logo size={32} />
        </Link>

        {/* Student search & Join with code (authenticated) */}
        {user && (
          <div className="hidden flex-1 items-center gap-2 md:flex">
            <div className="relative flex-1 max-w-[220px]">
              <input
                type="text"
                value={searchTerm}
                onChange={(e) => handleSearch(e.target.value)}
                placeholder="Search player or handle..."
                className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-xs text-slate-100 placeholder-slate-500 focus:border-sky-400 focus:outline-none"
              />
              {searchResults.length > 0 && (
                <div className="absolute left-0 right-0 top-full z-40 mt-1 rounded-lg border border-slate-700 bg-slate-900 py-1 shadow-xl">
                  {searchResults.map((s) => (
                    <button
                      key={s.id}
                      type="button"
                      onClick={() => {
                        setSearchTerm("");
                        setSearchResults([]);
                        navigate(`/u/${s.username}`);
                      }}
                      className="flex w-full items-center justify-between px-3 py-2 text-left text-xs hover:bg-slate-800"
                    >
                      <span className="font-medium text-white">
                        {s.full_name} <span className="text-slate-400">@{s.username}</span>
                      </span>
                      <span className="text-sky-400">{s.cf_handle || s.lc_username || ""}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>
            <form onSubmit={handleQuickJoin} className="flex items-center gap-1">
              <input
                type="text"
                maxLength={8}
                value={joinCode}
                onChange={(e) => setJoinCode(e.target.value.toUpperCase())}
                placeholder="Room code"
                className="w-24 rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1.5 font-mono text-xs uppercase text-slate-100 placeholder-slate-500 focus:border-sky-400 focus:outline-none"
              />
              <button
                type="submit"
                className="rounded-lg border border-sky-500/40 bg-sky-500/10 px-2.5 py-1.5 text-xs font-semibold text-sky-300 hover:bg-sky-500/20"
              >
                Join
              </button>
            </form>
          </div>
        )}

        {/* Desktop links */}
        <nav className="hidden items-center gap-1 md:flex">
          {user ? (
            <>
              <NavLink to="/" end className={navLinkClass}>
                Home
              </NavLink>
              <NavLink to="/arena" className={navLinkClass}>
                Arena
              </NavLink>
              <NavLink to="/leaderboards" className={navLinkClass}>
                Leaderboards
              </NavLink>
              <NavLink to={`/u/${user.username}`} className={navLinkClass}>
                Profile
              </NavLink>
              <NavLink to="/notifications" className={navLinkClass}>
                Alerts
                {unreadCount > 0 && (
                  <span className="ml-1.5 rounded-full bg-sky-500 px-1.5 py-0.5 text-[10px] font-bold text-slate-950">
                    {unreadCount}
                  </span>
                )}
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
                <NavLink to="/" end onClick={() => setMenuOpen(false)} className={navLinkClass}>
                  Home
                </NavLink>
                <NavLink to="/arena" onClick={() => setMenuOpen(false)} className={navLinkClass}>
                  Arena
                </NavLink>
                <NavLink to="/leaderboards" onClick={() => setMenuOpen(false)} className={navLinkClass}>
                  Leaderboards
                </NavLink>
                <NavLink to={`/u/${user.username}`} onClick={() => setMenuOpen(false)} className={navLinkClass}>
                  Profile
                </NavLink>
                <NavLink to="/notifications" onClick={() => setMenuOpen(false)} className={navLinkClass}>
                  Alerts {unreadCount > 0 ? `(${unreadCount})` : ""}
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
