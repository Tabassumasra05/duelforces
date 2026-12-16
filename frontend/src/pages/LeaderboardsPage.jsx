// Leaderboards page: separate Coding Activity (CF + LC solved) and Duel Elo (min 3 rated duels) boards.

import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";

export default function LeaderboardsPage() {
  const [board, setBoard] = useState("coding"); // coding | duel
  const [institute, setInstitute] = useState("");
  const [country, setCountry] = useState("");
  const [sortBy, setSortBy] = useState("combined");
  const [order, setOrder] = useState("desc");
  const [platform, setPlatform] = useState("all");
  const [mode, setMode] = useState("all");
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);

  const loadBoard = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (institute.trim()) params.set("institute", institute.trim());
      if (country.trim()) params.set("country", country.trim());

      if (board === "coding") {
        params.set("sort_by", sortBy);
        params.set("order", order);
        const res = await api.get(`/api/leaderboards/coding?${params.toString()}`);
        setRows(res);
      } else {
        params.set("platform", platform);
        params.set("mode", mode);
        const res = await api.get(`/api/leaderboards/duel?${params.toString()}`);
        setRows(res);
      }
    } finally {
      setLoading(false);
    }
  }, [board, institute, country, sortBy, order, platform, mode]);

  useEffect(() => {
    loadBoard();
  }, [loadBoard]);

  const toggleSort = (col) => {
    if (sortBy === col) {
      setOrder((o) => (o === "desc" ? "asc" : "desc"));
    } else {
      setSortBy(col);
      setOrder("desc");
    }
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">Leaderboards</h1>
          <p className="text-sm text-slate-400">
            Separate rankings for overall coding grind (CF + LC) and competitive Duel Elo.
          </p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={() => setBoard("coding")}
            className={`rounded-lg px-4 py-2 text-sm font-semibold ${
              board === "coding" ? "bg-sky-500 text-slate-950" : "border border-slate-700 text-slate-300"
            }`}
          >
            Coding Activity
          </button>
          <button
            onClick={() => setBoard("duel")}
            className={`rounded-lg px-4 py-2 text-sm font-semibold ${
              board === "duel" ? "bg-sky-500 text-slate-950" : "border border-slate-700 text-slate-300"
            }`}
          >
            Duel Elo
          </button>
        </div>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
        <input
          type="text"
          value={institute}
          onChange={(e) => setInstitute(e.target.value)}
          placeholder="Filter institute / college..."
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
        />
        <input
          type="text"
          value={country}
          onChange={(e) => setCountry(e.target.value)}
          placeholder="Filter country..."
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
        />
        {board === "duel" && (
          <>
            <select
              value={mode}
              onChange={(e) => setMode(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
            >
              <option value="all">All Modes</option>
              <option value="quick_match">Quick Match</option>
              <option value="duel">Duel Room</option>
              <option value="battle">Battle Room</option>
            </select>
            <select
              value={platform}
              onChange={(e) => setPlatform(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
            >
              <option value="all">All Platforms (Stats)</option>
              <option value="codeforces">Codeforces</option>
              <option value="leetcode">LeetCode</option>
              <option value="mix">Mix</option>
            </select>
          </>
        )}
        {board === "duel" && (
          <span className="text-xs text-slate-400">Requires at least 3 completed rated games to qualify.</span>
        )}
      </div>

      {/* Table */}
      <div className="overflow-x-auto rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
        {loading ? (
          <p className="py-6 text-center text-sm text-slate-400">Loading leaderboard...</p>
        ) : rows.length === 0 ? (
          <p className="py-6 text-center text-sm text-slate-400">
            {board === "duel"
              ? "No players have 3+ rated games matching these filters yet."
              : "No players match these filters."}
          </p>
        ) : board === "coding" ? (
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
              <tr>
                <th className="py-2.5 pr-4">Rank</th>
                <th className="py-2.5 pr-4">Player</th>
                <th className="py-2.5 pr-4">Institute</th>
                <th className="py-2.5 pr-4">Country</th>
                <th className="cursor-pointer py-2.5 pr-4 hover:text-sky-400" onClick={() => toggleSort("cf_solved")}>
                  CF Solved {sortBy === "cf_solved" ? (order === "desc" ? "↓" : "↑") : ""}
                </th>
                <th className="cursor-pointer py-2.5 pr-4 hover:text-sky-400" onClick={() => toggleSort("cf_rating")}>
                  CF Rating {sortBy === "cf_rating" ? (order === "desc" ? "↓" : "↑") : ""}
                </th>
                <th className="cursor-pointer py-2.5 pr-4 hover:text-sky-400" onClick={() => toggleSort("lc_solved")}>
                  LC Solved {sortBy === "lc_solved" ? (order === "desc" ? "↓" : "↑") : ""}
                </th>
                <th
                  className="cursor-pointer py-2.5 pr-4 hover:text-sky-400"
                  onClick={() => toggleSort("lc_contest_rating")}
                >
                  LC Rating {sortBy === "lc_contest_rating" ? (order === "desc" ? "↓" : "↑") : ""}
                </th>
                <th className="cursor-pointer py-2.5 hover:text-sky-400" onClick={() => toggleSort("combined")}>
                  Combined {sortBy === "combined" ? (order === "desc" ? "↓" : "↑") : ""}
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {rows.map((r) => (
                <tr key={r.user_id} className={r.is_me ? "bg-sky-500/15" : ""}>
                  <td className="py-2.5 pr-4 font-bold text-slate-200">#{r.rank}</td>
                  <td className="py-2.5 pr-4">
                    <Link to={`/u/${r.username}`} className="font-semibold text-white hover:text-sky-400">
                      {r.full_name}{" "}
                      <span className="text-xs font-normal text-slate-400">@{r.username}</span>
                      {r.is_me && <span className="ml-1.5 rounded bg-sky-500 px-1.5 py-0.5 text-[10px] font-bold text-slate-950">YOU</span>}
                    </Link>
                  </td>
                  <td className="py-2.5 pr-4 text-slate-300">{r.institute || "—"}</td>
                  <td className="py-2.5 pr-4 text-slate-300">{r.country || "—"}</td>
                  <td className="py-2.5 pr-4 text-slate-200">{r.cf_solved}</td>
                  <td className="py-2.5 pr-4 text-slate-200">{r.cf_rating ?? "—"}</td>
                  <td className="py-2.5 pr-4 text-slate-200">{r.lc_solved}</td>
                  <td className="py-2.5 pr-4 text-slate-200">{r.lc_contest_rating ?? "—"}</td>
                  <td className="py-2.5 font-bold text-sky-400">{r.combined_solved}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
              <tr>
                <th className="py-2.5 pr-4">Rank</th>
                <th className="py-2.5 pr-4">Player</th>
                <th className="py-2.5 pr-4">Played</th>
                <th className="py-2.5 pr-4">W</th>
                <th className="py-2.5 pr-4">L</th>
                <th className="py-2.5 pr-4">D</th>
                <th className="py-2.5 pr-4">Win Rate</th>
                <th className="py-2.5 pr-4">Duel Rating</th>
                <th className="py-2.5">Best Streak</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {rows.map((r) => (
                <tr key={r.user_id} className={r.is_me ? "bg-sky-500/15" : ""}>
                  <td className="py-2.5 pr-4 font-bold text-slate-200">#{r.rank}</td>
                  <td className="py-2.5 pr-4">
                    <Link to={`/u/${r.username}`} className="font-semibold text-white hover:text-sky-400">
                      {r.full_name}{" "}
                      <span className="text-xs font-normal text-slate-400">@{r.username}</span>
                      {r.is_me && <span className="ml-1.5 rounded bg-sky-500 px-1.5 py-0.5 text-[10px] font-bold text-slate-950">YOU</span>}
                    </Link>
                  </td>
                  <td className="py-2.5 pr-4 text-slate-200">{r.played}</td>
                  <td className="py-2.5 pr-4 text-emerald-300">{r.wins}</td>
                  <td className="py-2.5 pr-4 text-red-300">{r.losses}</td>
                  <td className="py-2.5 pr-4 text-slate-300">{r.draws}</td>
                  <td className="py-2.5 pr-4 text-slate-200">{r.win_rate}%</td>
                  <td className="py-2.5 pr-4 font-bold text-sky-400">{r.duel_rating}</td>
                  <td className="py-2.5 text-slate-200">{r.best_streak}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
