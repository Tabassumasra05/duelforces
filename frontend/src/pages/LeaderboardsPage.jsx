// Leaderboards page: separate Coding Activity (CF + LC solved) and Duel Elo (min 3 rated duels) boards.

import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowDown, ArrowUp, Code2, Search, Swords, Trophy } from "lucide-react";
import { api } from "../api/client";
import Badge from "../components/ui/Badge";
import Button from "../components/ui/Button";
import Card from "../components/ui/Card";
import EmptyState from "../components/ui/EmptyState";
import PageHeader from "../components/ui/PageHeader";
import { TableSkeleton } from "../components/ui/Skeleton";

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

  const renderSortIcon = (col) => {
    if (sortBy !== col) return null;
    return order === "desc" ? (
      <ArrowDown className="ml-1 inline h-3 w-3 text-sky-400" aria-hidden="true" />
    ) : (
      <ArrowUp className="ml-1 inline h-3 w-3 text-sky-400" aria-hidden="true" />
    );
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      <PageHeader
        icon={Trophy}
        title="Leaderboards"
        subtitle="Separate rankings for long-term coding practice (CF + LC) and competitive Duel Elo."
        actions={
          <div className="flex gap-2">
            <Button
              variant={board === "coding" ? "primary" : "secondary"}
              size="md"
              onClick={() => setBoard("coding")}
            >
              <Code2 className="h-4 w-4" aria-hidden="true" />
              Coding Activity
            </Button>
            <Button
              variant={board === "duel" ? "primary" : "secondary"}
              size="md"
              onClick={() => setBoard("duel")}
            >
              <Swords className="h-4 w-4" aria-hidden="true" />
              Duel Elo
            </Button>
          </div>
        }
      />

      {/* Filters */}
      <Card padding="sm" className="flex flex-wrap items-center gap-3">
        <div className="relative min-w-[180px] flex-1 sm:flex-initial">
          <Search
            className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500"
            aria-hidden="true"
          />
          <input
            type="text"
            value={institute}
            onChange={(e) => setInstitute(e.target.value)}
            placeholder="Filter institute / college..."
            className="w-full rounded-xl border border-slate-700 bg-slate-950 py-1.5 pl-8 pr-3 text-xs text-white placeholder-slate-500 focus:border-sky-400 focus:outline-none"
          />
        </div>
        <input
          type="text"
          value={country}
          onChange={(e) => setCountry(e.target.value)}
          placeholder="Filter country..."
          className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white placeholder-slate-500 focus:border-sky-400 focus:outline-none"
        />
        {board === "duel" && (
          <>
            <select
              value={mode}
              onChange={(e) => setMode(e.target.value)}
              className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white focus:border-sky-400 focus:outline-none"
            >
              <option value="all">All Modes</option>
              <option value="quick_match">Quick Match</option>
              <option value="duel">Duel Room</option>
              <option value="battle">Battle Room</option>
            </select>
            <select
              value={platform}
              onChange={(e) => setPlatform(e.target.value)}
              className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white focus:border-sky-400 focus:outline-none"
            >
              <option value="all">All Platforms (Stats)</option>
              <option value="codeforces">Codeforces</option>
              <option value="leetcode">LeetCode</option>
              <option value="mix">Mix</option>
            </select>
            <span className="text-xs text-slate-400">Requires at least 3 completed rated games to qualify.</span>
          </>
        )}
      </Card>

      {/* Table */}
      {loading ? (
        <TableSkeleton rows={7} />
      ) : rows.length === 0 ? (
        <EmptyState
          icon={Trophy}
          title={
            board === "duel"
              ? "No ranked players match these filters yet"
              : "No players match these filters"
          }
          description={
            board === "duel"
              ? "Play at least 3 rated games in Quick Match, Duel Room, or Battle Room to qualify."
              : "Try clearing the institute or country filters."
          }
          action={
            (institute || country) && (
              <Button
                variant="secondary"
                size="sm"
                onClick={() => {
                  setInstitute("");
                  setCountry("");
                }}
              >
                Clear Filters
              </Button>
            )
          }
        />
      ) : (
        <Card padding="none" className="overflow-hidden">
          <div className="max-h-[600px] overflow-auto">
            {board === "coding" ? (
              <table className="w-full text-left text-sm">
                <thead className="sticky top-0 z-10 border-b border-slate-800 bg-slate-950 text-xs uppercase text-slate-400">
                  <tr>
                    <th className="px-4 py-3">Rank</th>
                    <th className="px-4 py-3">Player</th>
                    <th className="px-4 py-3">Institute</th>
                    <th className="px-4 py-3">Country</th>
                    <th
                      className="cursor-pointer px-4 py-3 select-none hover:text-sky-400"
                      onClick={() => toggleSort("cf_solved")}
                    >
                      CF Solved{renderSortIcon("cf_solved")}
                    </th>
                    <th
                      className="cursor-pointer px-4 py-3 select-none hover:text-sky-400"
                      onClick={() => toggleSort("cf_rating")}
                    >
                      CF Rating{renderSortIcon("cf_rating")}
                    </th>
                    <th
                      className="cursor-pointer px-4 py-3 select-none hover:text-sky-400"
                      onClick={() => toggleSort("lc_solved")}
                    >
                      LC Solved{renderSortIcon("lc_solved")}
                    </th>
                    <th
                      className="cursor-pointer px-4 py-3 select-none hover:text-sky-400"
                      onClick={() => toggleSort("lc_contest_rating")}
                    >
                      LC Rating{renderSortIcon("lc_contest_rating")}
                    </th>
                    <th
                      className="cursor-pointer px-4 py-3 select-none hover:text-sky-400"
                      onClick={() => toggleSort("combined")}
                    >
                      Combined{renderSortIcon("combined")}
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {rows.map((r) => (
                    <tr key={r.user_id} className={r.is_me ? "bg-sky-500/15" : "even:bg-slate-950/40"}>
                      <td className="px-4 py-3 font-bold tabular-nums text-slate-200">#{r.rank}</td>
                      <td className="px-4 py-3">
                        <Link to={`/u/${r.username}`} className="font-semibold text-white hover:text-sky-400">
                          {r.full_name} <span className="text-xs font-normal text-slate-400">@{r.username}</span>
                        </Link>
                        {r.is_me && (
                          <Badge tone="sky" className="ml-2 px-1.5 py-0 text-[10px]">
                            YOU
                          </Badge>
                        )}
                      </td>
                      <td className="px-4 py-3 text-slate-300">{r.institute || "—"}</td>
                      <td className="px-4 py-3 text-slate-300">{r.country || "—"}</td>
                      <td className="px-4 py-3 tabular-nums text-slate-200">{r.cf_solved}</td>
                      <td className="px-4 py-3 tabular-nums text-slate-200">{r.cf_rating ?? "—"}</td>
                      <td className="px-4 py-3 tabular-nums text-slate-200">{r.lc_solved}</td>
                      <td className="px-4 py-3 tabular-nums text-slate-200">{r.lc_contest_rating ?? "—"}</td>
                      <td className="px-4 py-3 font-bold tabular-nums text-sky-400">{r.combined_solved}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <table className="w-full text-left text-sm">
                <thead className="sticky top-0 z-10 border-b border-slate-800 bg-slate-950 text-xs uppercase text-slate-400">
                  <tr>
                    <th className="px-4 py-3">Rank</th>
                    <th className="px-4 py-3">Player</th>
                    <th className="px-4 py-3">Played</th>
                    <th className="px-4 py-3">W</th>
                    <th className="px-4 py-3">L</th>
                    <th className="px-4 py-3">D</th>
                    <th className="px-4 py-3">Win Rate</th>
                    <th className="px-4 py-3">Duel Rating</th>
                    <th className="px-4 py-3">Best Streak</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {rows.map((r) => (
                    <tr key={r.user_id} className={r.is_me ? "bg-sky-500/15" : "even:bg-slate-950/40"}>
                      <td className="px-4 py-3 font-bold tabular-nums text-slate-200">#{r.rank}</td>
                      <td className="px-4 py-3">
                        <Link to={`/u/${r.username}`} className="font-semibold text-white hover:text-sky-400">
                          {r.full_name} <span className="text-xs font-normal text-slate-400">@{r.username}</span>
                        </Link>
                        {r.is_me && (
                          <Badge tone="sky" className="ml-2 px-1.5 py-0 text-[10px]">
                            YOU
                          </Badge>
                        )}
                      </td>
                      <td className="px-4 py-3 tabular-nums text-slate-200">{r.played}</td>
                      <td className="px-4 py-3 tabular-nums text-emerald-300">{r.wins}</td>
                      <td className="px-4 py-3 tabular-nums text-red-300">{r.losses}</td>
                      <td className="px-4 py-3 tabular-nums text-slate-300">{r.draws}</td>
                      <td className="px-4 py-3 tabular-nums text-slate-200">{r.win_rate}%</td>
                      <td className="px-4 py-3 font-bold tabular-nums text-sky-400">{r.duel_rating}</td>
                      <td className="px-4 py-3 tabular-nums text-slate-200">{r.best_streak}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </Card>
      )}
    </div>
  );
}
