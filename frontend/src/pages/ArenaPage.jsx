// Duel Arena page: discover students, challenge modal, open challenges, duel tabs, and live spectate.

import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import Avatar from "../components/Avatar";
import ChallengeForm from "../components/ChallengeForm";
import { useAuth } from "../context/AuthContext";
import { formatAcademicYear } from "../utils/iiita";
import { formatIST } from "../utils/time";

export default function ArenaPage() {
  const { user } = useAuth();
  const navigate = useNavigate();

  const [section, setSection] = useState("discover"); // discover | open | my | live
  const [myTab, setMyTab] = useState("incoming"); // incoming | outgoing | ongoing | completed

  // Discover filters
  const [q, setQ] = useState("");
  const [branch, setBranch] = useState("");
  const [year, setYear] = useState("");
  const [cfMin, setCfMin] = useState("");
  const [cfMax, setCfMax] = useState("");
  const [duelMin, setDuelMin] = useState("");
  const [duelMax, setDuelMax] = useState("");
  const [students, setStudents] = useState([]);

  // Challenges & duels
  const [openChallenges, setOpenChallenges] = useState([]);
  const [liveDuels, setLiveDuels] = useState([]);
  const [myDuels, setMyDuels] = useState({ incoming: [], outgoing: [], ongoing: [], completed: [] });
  const [compPlatform, setCompPlatform] = useState("all");
  const [compOpponent, setCompOpponent] = useState("");

  // Challenge form modal state
  const [challengeTarget, setChallengeTarget] = useState(null); // null = closed, { username, cf_rating } = open
  const [actionErr, setActionErr] = useState("");

  const loadDiscover = useCallback(async () => {
    const params = new URLSearchParams();
    if (q.trim()) params.set("q", q.trim());
    if (branch.trim()) params.set("branch", branch.trim());
    if (year) params.set("academic_year", year);
    if (cfMin) params.set("cf_min", cfMin);
    if (cfMax) params.set("cf_max", cfMax);
    if (duelMin) params.set("duel_min", duelMin);
    if (duelMax) params.set("duel_max", duelMax);
    const data = await api.get(`/api/users/discover?${params.toString()}`);
    setStudents(data);
  }, [q, branch, year, cfMin, cfMax, duelMin, duelMax]);

  const loadDuels = useCallback(async () => {
    const myParams = new URLSearchParams();
    myParams.set("platform", compPlatform);
    if (compOpponent.trim()) myParams.set("opponent", compOpponent.trim());

    const [openRes, liveRes, myRes] = await Promise.all([
      api.get("/api/duels/open"),
      api.get("/api/duels/live"),
      api.get(`/api/duels/my?${myParams.toString()}`),
    ]);
    setOpenChallenges(openRes);
    setLiveDuels(liveRes);
    setMyDuels(myRes);
  }, [compPlatform, compOpponent]);

  useEffect(() => {
    loadDiscover().catch(() => {});
  }, [loadDiscover]);

  useEffect(() => {
    loadDuels().catch(() => {});
  }, [loadDuels]);

  const handleAccept = async (duelId) => {
    setActionErr("");
    try {
      await api.post(`/api/duels/${duelId}/accept`);
      navigate(`/duels/${duelId}`);
    } catch (err) {
      setActionErr(err.message);
    }
  };

  const handleReject = async (duelId) => {
    setActionErr("");
    try {
      await api.post(`/api/duels/${duelId}/reject`);
      await loadDuels();
    } catch (err) {
      setActionErr(err.message);
    }
  };

  const handleCancel = async (duelId) => {
    setActionErr("");
    try {
      await api.post(`/api/duels/${duelId}/cancel`);
      await loadDuels();
    } catch (err) {
      setActionErr(err.message);
    }
  };

  const incomingCount = myDuels.incoming?.length || 0;
  const ongoingCount = myDuels.ongoing?.length || 0;

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">Duel Arena</h1>
          <p className="text-sm text-slate-400">
            Challenge IIITA batchmates, accept open battles, or spectate live matches.
          </p>
        </div>
        <button
          onClick={() => setChallengeTarget({ username: "", cf_rating: null })}
          className="rounded-lg bg-sky-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-sky-400"
        >
          + New Challenge
        </button>
      </div>

      {actionErr && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-2.5 text-sm text-red-300">
          {actionErr}
        </div>
      )}

      {challengeTarget !== null && (
        <ChallengeForm
          initialOpponent={challengeTarget.username}
          opponentCfRating={challengeTarget.cf_rating}
          onCreated={(duel) => {
            setChallengeTarget(null);
            navigate(`/duels/${duel.id}`);
          }}
          onCancel={() => setChallengeTarget(null)}
        />
      )}

      {/* Primary Arena section tabs */}
      <div className="flex flex-wrap gap-2 border-b border-slate-800 pb-3">
        {[
          { id: "discover", label: `Discover Students (${students.length})` },
          { id: "open", label: `Open Challenges (${openChallenges.length})` },
          { id: "my", label: `My Duels (${incomingCount + ongoingCount})` },
          { id: "live", label: `Live Now (${liveDuels.length})` },
        ].map((tab) => (
          <button
            key={tab.id}
            onClick={() => setSection(tab.id)}
            className={`rounded-lg px-4 py-2 text-sm font-semibold transition ${
              section === tab.id
                ? "bg-sky-500/15 text-sky-400 border border-sky-500/40"
                : "text-slate-400 hover:bg-slate-900 hover:text-white"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* DISCOVER STUDENTS */}
      {section === "discover" && (
        <div className="space-y-5">
          <div className="grid gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4 sm:grid-cols-4 lg:grid-cols-7">
            <input
              type="text"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search name / handle"
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white sm:col-span-2"
            />
            <input
              type="text"
              value={branch}
              onChange={(e) => setBranch(e.target.value)}
              placeholder="Branch (IT/ECE)"
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
            />
            <select
              value={year}
              onChange={(e) => setYear(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
            >
              <option value="">All Years</option>
              <option value="1">1st Year</option>
              <option value="2">2nd Year</option>
              <option value="3">3rd Year</option>
              <option value="4">4th Year</option>
            </select>
            <input
              type="number"
              value={cfMin}
              onChange={(e) => setCfMin(e.target.value)}
              placeholder="CF Min"
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
            />
            <input
              type="number"
              value={cfMax}
              onChange={(e) => setCfMax(e.target.value)}
              placeholder="CF Max"
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
            />
            <div className="flex gap-1.5">
              <input
                type="number"
                value={duelMin}
                onChange={(e) => setDuelMin(e.target.value)}
                placeholder="Elo Min"
                className="w-1/2 rounded-lg border border-slate-700 bg-slate-950 px-2 py-1.5 text-xs text-white"
              />
              <input
                type="number"
                value={duelMax}
                onChange={(e) => setDuelMax(e.target.value)}
                placeholder="Elo Max"
                className="w-1/2 rounded-lg border border-slate-700 bg-slate-950 px-2 py-1.5 text-xs text-white"
              />
            </div>
          </div>

          {students.length === 0 ? (
            <p className="text-sm text-slate-400">No students match your filters.</p>
          ) : (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {students.map((s) => (
                <div key={s.id} className="flex flex-col justify-between rounded-xl border border-slate-800 bg-slate-900/60 p-5">
                  <div>
                    <div className="flex items-start gap-3">
                      <Avatar user={s} size="md" />
                      <div className="min-w-0 flex-1">
                        <Link to={`/u/${s.username}`} className="block truncate font-semibold text-white hover:text-sky-400">
                          {s.full_name}
                        </Link>
                        <p className="text-xs text-slate-400">
                          @{s.username} • {s.branch || "IIITA"} • {formatAcademicYear(s.academic_year)}
                        </p>
                      </div>
                    </div>
                    <div className="mt-4 grid grid-cols-3 gap-2 rounded-lg border border-slate-800 bg-slate-950/60 p-2.5 text-center text-xs">
                      <div>
                        <p className="text-slate-400">CF Rating</p>
                        <p className="font-bold text-white">{s.cf_rating ?? "—"}</p>
                      </div>
                      <div>
                        <p className="text-slate-400">LC Solved</p>
                        <p className="font-bold text-white">{s.lc_solved}</p>
                      </div>
                      <div>
                        <p className="text-slate-400">Duel Elo</p>
                        <p className="font-bold text-sky-400">{s.duel_rating}</p>
                      </div>
                    </div>
                    <p className="mt-2 text-[11px] text-slate-500">
                      Last seen: {s.last_seen_at ? formatIST(s.last_seen_at) : "—"}
                    </p>
                  </div>
                  <div className="mt-4 flex gap-2">
                    <button
                      onClick={() => setChallengeTarget({ username: s.username, cf_rating: s.cf_rating })}
                      className="flex-1 rounded-lg bg-sky-500 py-1.5 text-xs font-semibold text-slate-950 hover:bg-sky-400"
                    >
                      Challenge
                    </button>
                    <Link
                      to={`/u/${s.username}`}
                      className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:text-white"
                    >
                      Profile
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* OPEN CHALLENGES */}
      {section === "open" && (
        <div className="space-y-3">
          {openChallenges.length === 0 ? (
            <p className="text-sm text-slate-400">No open challenges right now. Post one with "+ New Challenge"!</p>
          ) : (
            openChallenges.map((d) => (
              <div
                key={d.id}
                className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-800 bg-slate-900/60 p-4"
              >
                <div className="flex items-center gap-3">
                  <Avatar user={d.challenger} size="sm" />
                  <div>
                    <p className="text-sm font-semibold text-white">
                      @{d.challenger?.username} (Elo {d.challenger?.duel_rating})
                    </p>
                    <p className="text-xs text-slate-400">
                      {d.platform.toUpperCase()} • {d.problem_count} problem(s) • {d.duration_minutes}m •{" "}
                      {d.is_rated ? "Rated" : "Unrated"} • Expires {formatIST(d.invite_expires_at)}
                    </p>
                  </div>
                </div>
                <div className="flex gap-2">
                  {d.challenger?.id !== user?.id ? (
                    <button
                      onClick={() => handleAccept(d.id)}
                      className="rounded-lg bg-sky-500 px-4 py-1.5 text-xs font-semibold text-slate-950 hover:bg-sky-400"
                    >
                      Accept
                    </button>
                  ) : (
                    <button
                      onClick={() => handleCancel(d.id)}
                      className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300"
                    >
                      Cancel
                    </button>
                  )}
                  <Link
                    to={`/duels/${d.id}`}
                    className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:text-white"
                  >
                    Details
                  </Link>
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {/* MY DUELS */}
      {section === "my" && (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-2">
            {[
              { id: "incoming", label: `Incoming (${myDuels.incoming.length})` },
              { id: "outgoing", label: `Outgoing (${myDuels.outgoing.length})` },
              { id: "ongoing", label: `Ongoing (${myDuels.ongoing.length})` },
              { id: "completed", label: `Completed (${myDuels.completed.length})` },
            ].map((t) => (
              <button
                key={t.id}
                onClick={() => setMyTab(t.id)}
                className={`rounded-md px-3 py-1.5 text-xs font-semibold ${
                  myTab === t.id ? "bg-sky-500 text-slate-950" : "bg-slate-900 text-slate-300 hover:bg-slate-800"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          {myTab === "completed" && (
            <div className="flex flex-wrap gap-2">
              <select
                value={compPlatform}
                onChange={(e) => setCompPlatform(e.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
              >
                <option value="all">All Platforms</option>
                <option value="codeforces">Codeforces</option>
                <option value="leetcode">LeetCode</option>
                <option value="mix">Mix</option>
              </select>
              <input
                type="text"
                value={compOpponent}
                onChange={(e) => setCompOpponent(e.target.value)}
                placeholder="Filter by opponent..."
                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
              />
            </div>
          )}

          <div className="space-y-3">
            {(myDuels[myTab] || []).length === 0 ? (
              <p className="text-sm text-slate-400">No duels in this tab.</p>
            ) : (
              myDuels[myTab].map((d) => {
                const isChallenger = d.challenger?.id === user?.id;
                const opp = isChallenger ? d.opponent : d.challenger;
                const myDelta = isChallenger
                  ? d.challenger_rating_after !== null
                    ? d.challenger_rating_after - d.challenger_rating_before
                    : null
                  : d.opponent_rating_after !== null
                  ? d.opponent_rating_after - d.opponent_rating_before
                  : null;

                return (
                  <div
                    key={d.id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4"
                  >
                    <div>
                      <p className="text-sm font-semibold text-white">
                        Duel #{d.id} {opp ? `vs @${opp.username}` : "(Open Challenge)"} •{" "}
                        <span className="text-sky-400">{d.platform.toUpperCase()}</span>
                      </p>
                      <p className="text-xs text-slate-400">
                        {d.problem_count} problem(s) • {d.duration_minutes}m • {d.is_rated ? "Rated" : "Unrated"} • Status:{" "}
                        {d.status}
                        {d.status === "completed" && (
                          <>
                            {" "}
                            •{" "}
                            {d.is_draw
                              ? "Draw"
                              : d.winner_id === user?.id
                              ? "Won"
                              : "Lost"}
                            {myDelta !== null && ` (${myDelta >= 0 ? "+" : ""}${myDelta} Elo)`}
                          </>
                        )}
                      </p>
                    </div>
                    <div className="flex gap-2">
                      {myTab === "incoming" && (
                        <>
                          <button
                            onClick={() => handleAccept(d.id)}
                            className="rounded-lg bg-sky-500 px-3 py-1.5 text-xs font-semibold text-slate-950"
                          >
                            Accept
                          </button>
                          <button
                            onClick={() => handleReject(d.id)}
                            className="rounded-lg border border-red-500/40 px-3 py-1.5 text-xs text-red-300"
                          >
                            Reject
                          </button>
                        </>
                      )}
                      {myTab === "outgoing" && (
                        <button
                          onClick={() => handleCancel(d.id)}
                          className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300"
                        >
                          Cancel
                        </button>
                      )}
                      <Link
                        to={`/duels/${d.id}`}
                        className="rounded-lg border border-sky-500/40 px-3 py-1.5 text-xs font-semibold text-sky-300 hover:bg-sky-500/15"
                      >
                        {myTab === "ongoing" ? "Join" : "View"}
                      </Link>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>
      )}

      {/* LIVE NOW */}
      {section === "live" && (
        <div className="space-y-3">
          {liveDuels.length === 0 ? (
            <p className="text-sm text-slate-400">No live duels happening right now.</p>
          ) : (
            liveDuels.map((d) => (
              <div
                key={d.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4"
              >
                <div>
                  <p className="text-sm font-semibold text-white">
                    @{d.challenger?.username} ({d.scoreboard.challenger_solved}/{d.problem_count}) vs @
                    {d.opponent?.username} ({d.scoreboard.opponent_solved}/{d.problem_count})
                  </p>
                  <p className="text-xs text-slate-400">
                    {d.platform.toUpperCase()} • {d.status} • Ends {d.end_time ? formatIST(d.end_time) : "Ready Check"}
                  </p>
                </div>
                <Link
                  to={`/duels/${d.id}`}
                  className="rounded-lg border border-sky-500/40 bg-sky-500/10 px-4 py-1.5 text-xs font-semibold text-sky-300 hover:bg-sky-500/20"
                >
                  Spectate
                </Link>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
}
