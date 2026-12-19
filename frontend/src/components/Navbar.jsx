// Top navigation bar with Lucide icons, active route highlights, search, code join box, and mobile menu.

import { useEffect, useState } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import {
  Bell,
  FlaskConical,
  Hash,
  Home,
  LogOut,
  Menu,
  Search,
  Settings,
  ShieldCheck,
  Swords,
  Trophy,
  User,
  X,
} from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import Logo from "./Logo";
import Button, { buttonClass } from "./ui/Button";

export default function Navbar() {
  const { user, logout, mockMode } = useAuth();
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
    setMenuOpen(false);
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
    `inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-sm font-medium transition duration-150 ${
      isActive
        ? "border border-sky-500/35 bg-sky-500/15 text-sky-300 shadow-sm"
        : "border border-transparent text-slate-300 hover:bg-slate-800/75 hover:text-white"
    }`;

  return (
    <header className="sticky top-0 z-30 border-b border-slate-800/90 bg-slate-950/90 backdrop-blur">
      {mockMode && (
        <div className="flex items-center justify-center gap-2 border-b border-amber-500/30 bg-amber-500/15 px-4 py-1 text-xs font-medium text-amber-300">
          <FlaskConical className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>MOCK MODE ACTIVE (Simulated Codeforces &amp; LeetCode APIs)</span>
          {user && (
            <Link to="/dev/mock" className="font-semibold underline hover:text-white">
              Open Dev Simulator
            </Link>
          )}
        </div>
      )}

      <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3">
        <Link to="/" className="flex shrink-0 items-center rounded-lg" onClick={() => setMenuOpen(false)}>
          <Logo size={32} />
        </Link>

        {/* Player search & Join with code (desktop) */}
        {user && (
          <div className="hidden flex-1 items-center gap-2 lg:flex">
            <div className="relative max-w-[220px] flex-1">
              <Search
                className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500"
                aria-hidden="true"
              />
              <input
                type="text"
                value={searchTerm}
                onChange={(e) => handleSearch(e.target.value)}
                placeholder="Search player..."
                aria-label="Search player or handle"
                className="w-full rounded-xl border border-slate-800 bg-slate-900 py-1.5 pl-8 pr-3 text-xs text-slate-100 placeholder-slate-500 transition duration-150 focus:border-sky-400 focus:outline-none"
              />
              {searchResults.length > 0 && (
                <div className="absolute left-0 right-0 top-full z-40 mt-1.5 rounded-xl border border-slate-700 bg-slate-900 py-1 shadow-xl">
                  {searchResults.map((s) => (
                    <button
                      key={s.id}
                      type="button"
                      onClick={() => {
                        setSearchTerm("");
                        setSearchResults([]);
                        navigate(`/u/${s.username}`);
                      }}
                      className="flex w-full items-center justify-between px-3 py-2 text-left text-xs transition duration-150 hover:bg-slate-800"
                    >
                      <span className="truncate font-medium text-white">
                        {s.full_name} <span className="text-slate-400">@{s.username}</span>
                      </span>
                      <span className="ml-2 shrink-0 text-sky-400">{s.cf_handle || s.lc_username || ""}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>

            <form onSubmit={handleQuickJoin} className="flex items-center gap-1.5">
              <div className="relative">
                <Hash
                  className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500"
                  aria-hidden="true"
                />
                <input
                  type="text"
                  maxLength={8}
                  value={joinCode}
                  onChange={(e) => setJoinCode(e.target.value.toUpperCase())}
                  placeholder="Code"
                  aria-label="Room join code"
                  className="w-24 rounded-xl border border-slate-800 bg-slate-900 py-1.5 pl-7 pr-2 font-mono text-xs uppercase text-slate-100 placeholder-slate-500 transition duration-150 focus:border-sky-400 focus:outline-none"
                />
              </div>
              <Button type="submit" variant="soft" size="xs" className="py-1.5">
                Join
              </Button>
            </form>
          </div>
        )}

        {/* Desktop navigation */}
        <nav aria-label="Main navigation" className="hidden items-center gap-1 md:flex">
          {user ? (
            <>
              <NavLink to="/" end className={navLinkClass}>
                <Home className="h-4 w-4" aria-hidden="true" />
                <span>Home</span>
              </NavLink>
              <NavLink to="/arena" className={navLinkClass}>
                <Swords className="h-4 w-4" aria-hidden="true" />
                <span>Arena</span>
              </NavLink>
              <NavLink to="/leaderboards" className={navLinkClass}>
                <Trophy className="h-4 w-4" aria-hidden="true" />
                <span>Boards</span>
              </NavLink>
              <NavLink to={`/u/${user.username}`} className={navLinkClass}>
                <User className="h-4 w-4" aria-hidden="true" />
                <span>Profile</span>
              </NavLink>
              <NavLink to="/notifications" className={navLinkClass}>
                <Bell className="h-4 w-4" aria-hidden="true" />
                <span>Alerts</span>
                {unreadCount > 0 && (
                  <span className="ml-0.5 rounded-full bg-sky-500 px-1.5 py-0.5 text-[10px] font-bold leading-none text-slate-950">
                    {unreadCount}
                  </span>
                )}
              </NavLink>
              <NavLink to="/settings" aria-label="Settings" title="Settings" className={navLinkClass}>
                <Settings className="h-4 w-4" aria-hidden="true" />
                <span className="xl:inline hidden">Settings</span>
              </NavLink>
              {user.is_admin && (
                <NavLink to="/admin" className={navLinkClass}>
                  <ShieldCheck className="h-4 w-4" aria-hidden="true" />
                  <span>Admin</span>
                </NavLink>
              )}
              <Button variant="secondary" size="sm" onClick={handleLogout} className="ml-1.5">
                <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Logout</span>
              </Button>
            </>
          ) : (
            <>
              <Link to="/login" className={buttonClass("ghost", "sm")}>
                Login
              </Link>
              <Link to="/signup" className={buttonClass("primary", "sm")}>
                Sign Up
              </Link>
            </>
          )}
        </nav>

        {/* Mobile hamburger toggle */}
        <button
          type="button"
          onClick={() => setMenuOpen((o) => !o)}
          className="inline-flex items-center justify-center rounded-xl border border-slate-800 p-2 text-slate-300 transition duration-150 hover:bg-slate-800 hover:text-white md:hidden"
          aria-label="Toggle navigation menu"
          aria-expanded={menuOpen}
          aria-controls="mobile-nav"
        >
          {menuOpen ? <X className="h-5 w-5" aria-hidden="true" /> : <Menu className="h-5 w-5" aria-hidden="true" />}
        </button>
      </div>

      {/* Mobile menu */}
      {menuOpen && (
        <div id="mobile-nav" className="border-t border-slate-800 bg-slate-950 px-4 py-4 md:hidden">
          <div className="flex flex-col gap-2">
            {user && (
              <div className="mb-2 space-y-2">
                <div className="relative">
                  <Search
                    className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500"
                    aria-hidden="true"
                  />
                  <input
                    type="text"
                    value={searchTerm}
                    onChange={(e) => handleSearch(e.target.value)}
                    placeholder="Search player or handle..."
                    className="w-full rounded-xl border border-slate-800 bg-slate-900 py-2 pl-9 pr-3 text-xs text-slate-100 placeholder-slate-500 focus:border-sky-400 focus:outline-none"
                  />
                  {searchResults.length > 0 && (
                    <div className="mt-1 rounded-xl border border-slate-700 bg-slate-900 py-1">
                      {searchResults.map((s) => (
                        <button
                          key={s.id}
                          type="button"
                          onClick={() => {
                            setSearchTerm("");
                            setSearchResults([]);
                            setMenuOpen(false);
                            navigate(`/u/${s.username}`);
                          }}
                          className="flex w-full items-center justify-between px-3 py-2 text-left text-xs hover:bg-slate-800"
                        >
                          <span className="font-medium text-white">@{s.username}</span>
                          <span className="text-sky-400">{s.cf_handle || s.lc_username || ""}</span>
                        </button>
                      ))}
                    </div>
                  )}
                </div>

                <form onSubmit={handleQuickJoin} className="flex gap-2">
                  <input
                    type="text"
                    maxLength={8}
                    value={joinCode}
                    onChange={(e) => setJoinCode(e.target.value.toUpperCase())}
                    placeholder="Enter 6-char room code"
                    className="flex-1 rounded-xl border border-slate-800 bg-slate-900 px-3 py-2 font-mono text-xs uppercase text-slate-100 placeholder-slate-500 focus:border-sky-400 focus:outline-none"
                  />
                  <Button type="submit" variant="soft" size="sm">
                    Join
                  </Button>
                </form>
              </div>
            )}

            {user ? (
              <>
                <NavLink to="/" end onClick={() => setMenuOpen(false)} className={navLinkClass}>
                  <Home className="h-4 w-4" aria-hidden="true" />
                  <span>Home</span>
                </NavLink>
                <NavLink to="/arena" onClick={() => setMenuOpen(false)} className={navLinkClass}>
                  <Swords className="h-4 w-4" aria-hidden="true" />
                  <span>Arena</span>
                </NavLink>
                <NavLink to="/leaderboards" onClick={() => setMenuOpen(false)} className={navLinkClass}>
                  <Trophy className="h-4 w-4" aria-hidden="true" />
                  <span>Leaderboards</span>
                </NavLink>
                <NavLink to={`/u/${user.username}`} onClick={() => setMenuOpen(false)} className={navLinkClass}>
                  <User className="h-4 w-4" aria-hidden="true" />
                  <span>Profile</span>
                </NavLink>
                <NavLink to="/notifications" onClick={() => setMenuOpen(false)} className={navLinkClass}>
                  <Bell className="h-4 w-4" aria-hidden="true" />
                  <span>Alerts</span>
                  {unreadCount > 0 && (
                    <span className="ml-auto rounded-full bg-sky-500 px-2 py-0.5 text-[10px] font-bold text-slate-950">
                      {unreadCount}
                    </span>
                  )}
                </NavLink>
                <NavLink to="/settings" onClick={() => setMenuOpen(false)} className={navLinkClass}>
                  <Settings className="h-4 w-4" aria-hidden="true" />
                  <span>Settings</span>
                </NavLink>
                {user.is_admin && (
                  <NavLink to="/admin" onClick={() => setMenuOpen(false)} className={navLinkClass}>
                    <ShieldCheck className="h-4 w-4" aria-hidden="true" />
                    <span>Admin</span>
                  </NavLink>
                )}
                <Button
                  variant="secondary"
                  size="md"
                  onClick={() => {
                    setMenuOpen(false);
                    handleLogout();
                  }}
                  className="mt-2 w-full justify-start"
                >
                  <LogOut className="h-4 w-4" aria-hidden="true" />
                  <span>Logout</span>
                </Button>
              </>
            ) : (
              <>
                <Link to="/login" onClick={() => setMenuOpen(false)} className={buttonClass("secondary", "md")}>
                  Login
                </Link>
                <Link to="/signup" onClick={() => setMenuOpen(false)} className={buttonClass("primary", "md")}>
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
