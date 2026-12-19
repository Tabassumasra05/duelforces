// Home / Arena page: 3 game modes (Quick Match, Duel Room, Battle Room), join-with-code, open rooms, live spectate, invites, discover.

import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import Avatar from "../components/Avatar";
import RoomForm from "../components/RoomForm";
import { useAuth } from "../context/AuthContext";
import { formatIST } from "../utils/time";

function formatTimer(secs) {
  const s = Math.max(0, Math.floor(secs || 0));
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return `${m}:${String(rem).padStart(2, "0")}`;
}

export default function ArenaPage() {
  const { user } = useAuth();
  const navigate = useNavigate();

  const [section, setSection] = useState("open"); // open | live | my | discover
  const [joinCode, setJoinCode] = useState("");
  const [createMode, setCreateMode] = useState(null); // null | "DUEL" | "BATTLE" | { mode:"DUEL", invite:"username" }

  // Quick Match state
  const [qmPlatform, setQmPlatform] = useState("codeforces");
  const [qmCount, setQmCount] = useState(1);
  const [qmState, setQmState] = useState({ status: "idle" }); // idle | searching
  const [qmErr, setQmErr] = useState("");
  const [qmMissing, setQmMissing] = useState(null);

  // Discover filters
  const [q, setQ] = useState("");
  const [institute, setInstitute] = useState("");
  const [country, setCountry] = useState("");
  const [cfMin, setCfMin] = useState("");
  const [cfMax, setCfMax] = useState("");
  const [duelMin, setDuelMin] = useState("");
  const [duelMax, setDuelMax] = useState("");
  const [students, setStudents] = useState([]);

  // Rooms & Duels
  const [openRooms, setOpenRooms] = useState([]);
  const [liveRooms, setLiveRooms] = useState([]);
  const [liveDuels, setLiveDuels] = useState([]);
  const [myRooms, setMyRooms] = useState({ active: [], incoming_invites: [], history: [] });

  const [actionErr, setActionErr] = useState("");
  const [missingPlat, setMissingPlat] = useState(null);

  const loadDiscover = useCallback(async () => {
    const params = new URLSearchParams();
    if (q.trim()) params.set("q", q.trim());
    if (institute.trim()) params.set("institute", institute.trim());
    if (country.trim()) params.set("country", country.trim());
    if (cfMin) params.set("cf_min", cfMin);
    if (cfMax) params.set("cf_max", cfMax);
    if (duelMin) params.set("duel_min", duelMin);
    if (duelMax) params.set("duel_max", duelMax);
    const data = await api.get(`/api/users/discover?${params.toString()}`);
    setStudents(data);
  }, [q, institute, country, cfMin, cfMax, duelMin, duelMax]);

  const loadArenaData = useCallback(async () => {
    const [oRooms, lRooms, lDuels, mRooms] = await Promise.all([
      api.get("/api/rooms/open"),
      api.get("/api/rooms/live"),
      api.get("/api/duels/live"),
      api.get("/api/rooms/my"),
    ]);
    setOpenRooms(oRooms);
    setLiveRooms(lRooms);
    setLiveDuels(lDuels);
    setMyRooms(mRooms);
  }, []);

  useEffect(() => {
    loadDiscover().catch(() => {});
  }, [loadDiscover]);

  useEffect(() => {
    loadArenaData().catch(() => {});
  }, [loadArenaData]);

  // Quick Match 3-second polling while searching
  useEffect(() => {
    if (qmState.status !== "searching") return;
    const interval = setInterval(async () => {
      try {
        const res = await api.post("/api/matchmaking/poll");
        if (res.status === "matched" && res.room_code) {
          setQmState({ status: "idle" });
          navigate(`/room/${res.room_code}`);
        } else if (res.status === "searching") {
          setQmState(res);
        } else {
          setQmState({ status: "idle" });
        }
      } catch (err) {
        setQmErr(err.message);
        setQmState({ status: "idle" });
      }
    }, 3000);
    return () => clearInterval(interval);
  }, [qmState.status, navigate]);

  // Local 1-second timer increment while searching
  useEffect(() => {
    if (qmState.status !== "searching") return;
    const t = setInterval(() => {
      setQmState((prev) =>
        prev.status === "searching" ? { ...prev, elapsed_seconds: (prev.elapsed_seconds || 0) + 1 } : prev
      );
    }, 1000);
    return () => clearInterval(t);
  }, [qmState.status]);

  const startQuickMatch = async () => {
    setQmErr("");
    setQmMissing(null);
    try {
      const res = await api.post("/api/matchmaking/join", {
        platform: qmPlatform,
        problem_count: qmCount,
      });
      if (res.status === "matched" && res.room_code) {
        navigate(`/room/${res.room_code}`);
      } else {
        setQmState(res);
      }
    } catch (err) {
      setQmErr(err.message || "Could not join matchmaking.");
      setQmMissing(err.missing_platform || null);
    }
  };

  const cancelQuickMatch = async () => {
    await api.post("/api/matchmaking/cancel");
    setQmState({ status: "idle" });
  };

  const handleJoinCode = async (e) => {
    e.preventDefault();
    const cleaned = joinCode.trim().toUpperCase();
    if (!cleaned) return;
    setActionErr("");
    setMissingPlat(null);
    try {
      const room = await api.post("/api/rooms/join", { code: cleaned });
      navigate(`/room/${room.code}`);
    } catch (err) {
      setActionErr(err.message);
      setMissingPlat(err.missing_platform || null);
    }
  };

  const joinRoomDirect = async (code) => {
    setActionErr("");
    setMissingPlat(null);
    try {
      const room = await api.post("/api/rooms/join", { code });
      navigate(`/room/${room.code}`);
    } catch (err) {
      setActionErr(err.message);
      setMissingPlat(err.missing_platform || null);
    }
  };

  const declineInvite = async (code) => {
    await api.post(`/api/rooms/${code}/decline-invite`);
    await loadArenaData();
  };

  const activeRoom = myRooms.active?.[0] || null;
  const inviteCount = myRooms.incoming_invites?.length || 0;

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      {/* Active room banner */}
      {activeRoom && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-sky-500/40 bg-sky-500/10 px-4 py-3 text-sm">
          <div>
            <strong className="text-sky-300">Active Room: {activeRoom.code}</strong>{" "}
            <span className="text-slate-300">
              ({activeRoom.mode.replace("_", " ")} • {activeRoom.status})
            </span>
          </div>
          <Link
            to={`/room/${activeRoom.code}`}
            className="rounded-lg bg-sky-500 px-4 py-1.5 text-xs font-semibold text-slate-950"
          >
            Rejoin Room →
          </Link>
        </div>
      )}

      {actionErr && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-2.5 text-sm text-red-300">
          {actionErr}{" "}
          {missingPlat && user && (
            <Link to={`/u/${user.username}`} className="font-semibold text-sky-300 underline">
              Verify now →
            </Link>
          )}
        </div>
      )}

      {/* Four game mode cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {/* Card 1: Quick Match */}
        <div className="flex flex-col justify-between rounded-2xl border border-sky-500/30 bg-slate-900/70 p-6">
          <div>
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold uppercase tracking-wider text-sky-400">⚡ Quick Match</span>
              <span className="rounded bg-sky-500/15 px-2 py-0.5 text-[11px] text-sky-300">Ranked 1v1</span>
            </div>
            <h2 className="mt-2 text-lg font-bold text-white">Instant Matchmaking</h2>
            <p className="mt-1 text-xs text-slate-400">
              Choose platform and 1–3 problems (30 min, rated). Matches closest Duel Elo on the same settings.
            </p>
            <div className="mt-4 flex gap-1.5">
              {["codeforces", "leetcode", "mix"].map((p) => (
                <button
                  key={p}
                  type="button"
                  disabled={qmState.status === "searching"}
                  onClick={() => {
                    setQmPlatform(p);
                    if (p === "mix" && qmCount < 2) setQmCount(2);
                  }}
                  className={`flex-1 rounded-md border px-2 py-1 text-xs font-semibold capitalize ${
                    qmPlatform === p
                      ? "border-sky-400 bg-sky-500/15 text-sky-300"
                      : "border-slate-700 text-slate-400"
                  }`}
                >
                  {p}
                </button>
              ))}
            </div>
            <div className="mt-2 flex items-center gap-1.5">
              <span className="text-[11px] text-slate-400">Problems:</span>
              {[1, 2, 3].map((cnt) => (
                <button
                  key={cnt}
                  type="button"
                  disabled={qmState.status === "searching" || (qmPlatform === "mix" && cnt === 1)}
                  onClick={() => setQmCount(cnt)}
                  className={`flex-1 rounded-md border px-2 py-1 text-xs font-semibold disabled:opacity-35 ${
                    qmCount === cnt
                      ? "border-sky-400 bg-sky-500/15 text-sky-300"
                      : "border-slate-700 text-slate-400"
                  }`}
                >
                  {cnt}
                </button>
              ))}
            </div>
            {qmErr && (
              <p className="mt-2 text-xs text-red-300">
                {qmErr}{" "}
                {qmMissing && user && (
                  <Link to={`/u/${user.username}`} className="underline text-sky-300">
                    Verify now →
                  </Link>
                )}
              </p>
            )}
          </div>

          <div className="mt-4">
            {qmState.status === "searching" ? (
              <div className="space-y-2 rounded-xl border border-sky-500/40 bg-slate-950/80 p-3 text-xs">
                <div className="flex items-center justify-between font-semibold text-sky-300">
                  <span>Searching... ({formatTimer(qmState.elapsed_seconds)})</span>
                  <span>{qmState.queue_count || 1} in queue</span>
                </div>
                <p className="text-slate-400">
                  {qmState.problem_count || qmCount} problem(s) • Window:{" "}
                  {qmState.rating_window ? `±${qmState.rating_window}` : "Any rating"}
                </p>
                <button
                  type="button"
                  onClick={cancelQuickMatch}
                  className="w-full rounded-lg border border-red-500/40 py-1.5 text-xs font-semibold text-red-300 hover:bg-red-500/10"
                >
                  Cancel Search
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={startQuickMatch}
                className="w-full rounded-lg bg-sky-500 py-2.5 text-sm font-semibold text-slate-950 hover:bg-sky-400"
              >
                Find Match
              </button>
            )}
          </div>
        </div>

        {/* Card 2: Duel Room */}
        <div className="flex flex-col justify-between rounded-2xl border border-slate-800 bg-slate-900/70 p-6">
          <div>
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold uppercase tracking-wider text-sky-400">⚔️ Duel Room</span>
              <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-300">1v1 Room</span>
            </div>
            <h2 className="mt-2 text-lg font-bold text-white">Private or Open 1v1</h2>
            <p className="mt-1 text-xs text-slate-400">
              Custom problems, tags, rating range, and 10–180m timer. Share a 6-char room code or challenge directly.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setCreateMode({ mode: "DUEL", invite: "" })}
            className="mt-4 w-full rounded-lg border border-sky-500/50 bg-sky-500/15 py-2.5 text-sm font-semibold text-sky-300 hover:bg-sky-500/25"
          >
            Create Duel Room
          </button>
        </div>

        {/* Card 3: Battle Room */}
        <div className="flex flex-col justify-between rounded-2xl border border-slate-800 bg-slate-900/70 p-6">
          <div>
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold uppercase tracking-wider text-sky-400">👥 Battle Room</span>
              <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-300">3–10 Players</span>
            </div>
            <h2 className="mt-2 text-lg font-bold text-white">Multi-Player Contest</h2>
            <p className="mt-1 text-xs text-slate-400">
              Mini ICPC scoreboard, podium finish (1st/2nd/3rd), and optional pairwise Elo rating updates.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setCreateMode({ mode: "BATTLE", invite: "" })}
            className="mt-4 w-full rounded-lg border border-sky-500/50 bg-sky-500/15 py-2.5 text-sm font-semibold text-sky-300 hover:bg-sky-500/25"
          >
            Create Battle Room
          </button>
        </div>

        {/* Card 4: Solo Practice */}
        <div className="flex flex-col justify-between rounded-2xl border border-slate-800 bg-slate-900/70 p-6">
          <div>
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold uppercase tracking-wider text-sky-400">🎯 Solo Practice</span>
              <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-300">Unrated • 1P</span>
            </div>
            <h2 className="mt-2 text-lg font-bold text-white">Solo Practice</h2>
            <p className="mt-1 text-xs text-slate-400">
              Practice alone with duel-style settings, smart defaults from your profile, weak topics, PBs, and upsolve list.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setCreateMode({ mode: "SOLO", invite: "" })}
            className="mt-4 w-full rounded-lg border border-sky-500/50 bg-sky-500/15 py-2.5 text-sm font-semibold text-sky-300 hover:bg-sky-500/25"
          >
            Start Solo Practice
          </button>
        </div>
      </div>

      {/* Join with code box */}
      <form
        onSubmit={handleJoinCode}
        className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4"
      >
        <div>
          <h3 className="text-sm font-semibold text-white">Have a 6-character room code?</h3>
          <p className="text-xs text-slate-400">Codes are case-insensitive (e.g. K7M2XP).</p>
        </div>
        <div className="flex gap-2">
          <input
            type="text"
            maxLength={8}
            value={joinCode}
            onChange={(e) => setJoinCode(e.target.value.toUpperCase())}
            placeholder="Enter code"
            className="w-36 rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2 font-mono text-sm uppercase tracking-widest text-white focus:border-sky-400 focus:outline-none"
          />
          <button
            type="submit"
            className="rounded-lg bg-sky-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-sky-400"
          >
            Join Room
          </button>
        </div>
      </form>

      {createMode && (
        <RoomForm
          mode={createMode.mode}
          initialInvitedUsername={createMode.invite}
          onSuccess={(room) => {
            setCreateMode(null);
            navigate(`/room/${room.code}`);
          }}
          onCancel={() => setCreateMode(null)}
        />
      )}

      {/* Arena Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-slate-800 pb-3">
        {[
          { id: "open", label: `Open Rooms (${openRooms.length})` },
          { id: "live", label: `Live Now (${liveRooms.length + liveDuels.length})` },
          { id: "my", label: `My Invites & Games (${inviteCount})` },
          { id: "discover", label: `Discover Players (${students.length})` },
        ].map((tab) => (
          <button
            key={tab.id}
            onClick={() => setSection(tab.id)}
            className={`rounded-lg px-4 py-2 text-sm font-semibold transition ${
              section === tab.id
                ? "border border-sky-500/40 bg-sky-500/15 text-sky-400"
                : "text-slate-400 hover:bg-slate-900 hover:text-white"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* OPEN ROOMS */}
      {section === "open" && (
        <div className="space-y-3">
          {openRooms.length === 0 ? (
            <p className="text-sm text-slate-400">No public rooms waiting right now. Create a public Duel or Battle Room!</p>
          ) : (
            openRooms.map((r) => (
              <div
                key={r.id}
                className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-800 bg-slate-900/60 p-4"
              >
                <div>
                  <p className="text-sm font-semibold text-white">
                    <span className="font-mono text-sky-400">{r.code}</span> • {r.mode} hosted by @{r.host_username}
                  </p>
                  <p className="text-xs text-slate-400">
                    {r.platform.toUpperCase()} • {r.problem_count} problem(s) • {r.duration_minutes}m •{" "}
                    {r.players.length}/{r.max_players} players • {r.is_rated ? "Rated" : "Unrated"}
                  </p>
                </div>
                <button
                  onClick={() => joinRoomDirect(r.code)}
                  className="rounded-lg bg-sky-500 px-4 py-1.5 text-xs font-semibold text-slate-950 hover:bg-sky-400"
                >
                  Join Room
                </button>
              </div>
            ))
          )}
        </div>
      )}

      {/* LIVE NOW */}
      {section === "live" && (
        <div className="space-y-3">
          {liveRooms.length === 0 && liveDuels.length === 0 ? (
            <p className="text-sm text-slate-400">No live games right now.</p>
          ) : (
            <>
              {liveRooms.map((r) => (
                <div
                  key={`room-${r.id}`}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4"
                >
                  <div>
                    <p className="text-sm font-semibold text-white">
                      {r.mode.replace("_", " ")} ({r.code}) • {r.players.length} players
                    </p>
                    <p className="text-xs text-slate-400">
                      {r.platform.toUpperCase()} • {r.status} •{" "}
                      {r.end_time ? `Ends ${formatIST(r.end_time)}` : "Ready Check"}
                    </p>
                  </div>
                  <Link
                    to={`/room/${r.code}`}
                    className="rounded-lg border border-sky-500/40 bg-sky-500/10 px-4 py-1.5 text-xs font-semibold text-sky-300"
                  >
                    Spectate
                  </Link>
                </div>
              ))}
              {liveDuels.map((d) => (
                <div
                  key={`duel-${d.id}`}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4"
                >
                  <div>
                    <p className="text-sm font-semibold text-white">
                      @{d.challenger?.username} vs @{d.opponent?.username}
                    </p>
                    <p className="text-xs text-slate-400">{d.platform.toUpperCase()} • {d.status}</p>
                  </div>
                  <Link
                    to={`/duels/${d.id}`}
                    className="rounded-lg border border-sky-500/40 bg-sky-500/10 px-4 py-1.5 text-xs font-semibold text-sky-300"
                  >
                    Spectate
                  </Link>
                </div>
              ))}
            </>
          )}
        </div>
      )}

      {/* MY INVITATIONS & GAMES */}
      {section === "my" && (
        <div className="space-y-6">
          <div>
            <h3 className="mb-3 text-sm font-semibold uppercase tracking-wider text-slate-300">
              Incoming Duel Room Invitations ({inviteCount})
            </h3>
            {inviteCount === 0 ? (
              <p className="text-xs text-slate-500">No pending Duel Room invitations.</p>
            ) : (
              <div className="space-y-2.5">
                {myRooms.incoming_invites.map((r) => (
                  <div
                    key={r.id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-sky-500/30 bg-sky-500/10 p-4"
                  >
                    <div>
                      <p className="text-sm font-semibold text-white">
                        Invite from @{r.host_username} • Room {r.code}
                      </p>
                      <p className="text-xs text-slate-300">
                        {r.platform.toUpperCase()} • {r.problem_count} problem(s) • {r.duration_minutes}m •{" "}
                        {r.is_rated ? "Rated" : "Unrated"}
                      </p>
                    </div>
                    <div className="flex gap-2">
                      <button
                        onClick={() => joinRoomDirect(r.code)}
                        className="rounded-lg bg-sky-500 px-3.5 py-1.5 text-xs font-semibold text-slate-950"
                      >
                        Accept &amp; Join
                      </button>
                      <button
                        onClick={() => declineInvite(r.code)}
                        className="rounded-lg border border-red-500/40 px-3 py-1.5 text-xs text-red-300"
                      >
                        Reject
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div>
            <h3 className="mb-3 text-sm font-semibold uppercase tracking-wider text-slate-300">
              Recent Room History ({myRooms.history.length})
            </h3>
            {myRooms.history.length === 0 ? (
              <p className="text-xs text-slate-500">No completed or cancelled rooms yet.</p>
            ) : (
              <div className="space-y-2">
                {myRooms.history.map((r) => (
                  <Link
                    key={r.id}
                    to={`/room/${r.code}`}
                    className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-900/60 px-4 py-3 text-xs hover:border-sky-500/40"
                  >
                    <span>
                      <strong className="text-white">{r.mode.replace("_", " ")} ({r.code})</strong> •{" "}
                      {r.platform.toUpperCase()} • {r.players.length}p
                    </span>
                    <span className="font-semibold text-sky-400">{r.status}</span>
                  </Link>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* DISCOVER PLAYERS */}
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
              value={institute}
              onChange={(e) => setInstitute(e.target.value)}
              placeholder="Institute / College"
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
            />
            <input
              type="text"
              value={country}
              onChange={(e) => setCountry(e.target.value)}
              placeholder="Country"
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
            />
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
            <p className="text-sm text-slate-400">No players match your filters.</p>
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
                          @{s.username}
                          {s.institute ? ` • ${s.institute}` : ""}
                          {s.country ? ` • ${s.country}` : ""}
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
                      onClick={() => setCreateMode({ mode: "DUEL", invite: s.username })}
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
    </div>
  );
}
