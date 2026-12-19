// Arena page: 4 game modes (Quick Match, Duel Room, Battle Room, Solo Practice), join code, open rooms, live spectate, invites, discover.

import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  AlertCircle,
  ArrowRight,
  Compass,
  DoorOpen,
  Eye,
  Hash,
  Inbox,
  Radio,
  Search,
  Sparkles,
  Swords,
  Target,
  Users,
  Zap,
} from "lucide-react";
import { api } from "../api/client";
import Avatar from "../components/Avatar";
import RoomForm from "../components/RoomForm";
import Badge from "../components/ui/Badge";
import Button, { buttonClass } from "../components/ui/Button";
import Card from "../components/ui/Card";
import EmptyState from "../components/ui/EmptyState";
import PageHeader from "../components/ui/PageHeader";
import { CardsSkeleton } from "../components/ui/Skeleton";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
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
  const toast = useToast();

  const [section, setSection] = useState("open"); // open | live | my | discover
  const [joinCode, setJoinCode] = useState("");
  const [createMode, setCreateMode] = useState(null); // null | { mode, invite }

  // Quick Match state
  const [qmPlatform, setQmPlatform] = useState("codeforces");
  const [qmCount, setQmCount] = useState(1);
  const [qmState, setQmState] = useState({ status: "idle" });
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
  const [discoverLoading, setDiscoverLoading] = useState(true);

  // Rooms & Duels
  const [openRooms, setOpenRooms] = useState([]);
  const [liveRooms, setLiveRooms] = useState([]);
  const [liveDuels, setLiveDuels] = useState([]);
  const [myRooms, setMyRooms] = useState({ active: [], incoming_invites: [], history: [] });
  const [arenaLoading, setArenaLoading] = useState(true);

  const [actionErr, setActionErr] = useState("");
  const [missingPlat, setMissingPlat] = useState(null);

  const loadDiscover = useCallback(async () => {
    try {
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
    } finally {
      setDiscoverLoading(false);
    }
  }, [q, institute, country, cfMin, cfMax, duelMin, duelMax]);

  const loadArenaData = useCallback(async () => {
    try {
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
    } finally {
      setArenaLoading(false);
    }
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
          toast.success("Match found! Opening room...");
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
  }, [qmState.status, navigate, toast]);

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
        toast.success("Match found!");
        navigate(`/room/${res.room_code}`);
      } else {
        setQmState(res);
        toast.info("Searching for an opponent...");
      }
    } catch (err) {
      setQmErr(err.message || "Could not join matchmaking.");
      setQmMissing(err.missing_platform || null);
    }
  };

  const cancelQuickMatch = async () => {
    await api.post("/api/matchmaking/cancel");
    setQmState({ status: "idle" });
    toast.info("Matchmaking cancelled.");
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
    toast.info(`Declined invite for room ${code}.`);
    await loadArenaData();
  };

  const activeRoom = myRooms.active?.[0] || null;
  const inviteCount = myRooms.incoming_invites?.length || 0;

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      <PageHeader
        icon={Swords}
        title="DuelForces Arena"
        subtitle="Pick a game mode — Quick Match, Duel Room, Battle Room, or Solo Practice — or join a room by code."
      />

      {/* Active room banner */}
      {activeRoom && (
        <Card variant="accent" padding="sm" className="flex flex-wrap items-center justify-between gap-3">
          <div className="text-sm">
            <strong className="text-sky-300">
              {activeRoom.mode === "SOLO" ? "Active Solo Practice" : `Active Room: ${activeRoom.code}`}
            </strong>{" "}
            <span className="text-slate-300">
              ({activeRoom.mode.replace("_", " ")} • {activeRoom.status.replace("_", " ")})
            </span>
          </div>
          <Link to={`/room/${activeRoom.code}`} className={buttonClass("primary", "sm")}>
            {activeRoom.mode === "SOLO" ? "Resume Practice" : "Rejoin Room"}
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </Card>
      )}

      {actionErr && (
        <div className="flex flex-wrap items-center gap-2 rounded-xl border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-300">
          <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{actionErr}</span>
          {missingPlat && user && (
            <Link to={`/u/${user.username}`} className="font-semibold text-sky-300 underline">
              Verify now →
            </Link>
          )}
        </div>
      )}

      {/* Four uniform game mode cards (4 cols lg, 2x2 sm/md, 1 col mobile) */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {/* Card 1: Quick Match */}
        <Card hover variant="default" className="flex flex-col justify-between border-sky-500/35">
          <div>
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-sky-400">
                <Zap className="h-4 w-4" aria-hidden="true" />
                Quick Match
              </span>
              <Badge tone="sky">Ranked 1v1</Badge>
            </div>
            <h2 className="mt-2.5 text-lg font-bold text-white">Instant Matchmaking</h2>
            <p className="mt-1 text-xs leading-relaxed text-slate-400">
              1–3 problems (30m, rated). Matches closest Duel Elo on the same settings.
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
                  className={`flex-1 rounded-lg border px-2 py-1 text-xs font-semibold capitalize transition duration-150 ${
                    qmPlatform === p
                      ? "border-sky-400 bg-sky-500/15 text-sky-300"
                      : "border-slate-700 text-slate-400 hover:text-white"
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
                  className={`flex-1 rounded-lg border px-2 py-1 text-xs font-semibold transition duration-150 disabled:opacity-35 ${
                    qmCount === cnt
                      ? "border-sky-400 bg-sky-500/15 text-sky-300"
                      : "border-slate-700 text-slate-400 hover:text-white"
                  }`}
                >
                  {cnt}
                </button>
              ))}
            </div>

            {qmErr && (
              <p className="mt-2.5 text-xs text-red-300">
                {qmErr}{" "}
                {qmMissing && user && (
                  <Link to={`/u/${user.username}`} className="text-sky-300 underline">
                    Verify now →
                  </Link>
                )}
              </p>
            )}
          </div>

          <div className="mt-5">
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
                <Button variant="dangerOutline" size="xs" onClick={cancelQuickMatch} className="w-full py-1.5">
                  Cancel Search
                </Button>
              </div>
            ) : (
              <Button variant="primary" size="md" onClick={startQuickMatch} className="w-full">
                <Zap className="h-4 w-4" aria-hidden="true" />
                Find Match
              </Button>
            )}
          </div>
        </Card>

        {/* Card 2: Duel Room */}
        <Card hover className="flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-sky-400">
                <Swords className="h-4 w-4" aria-hidden="true" />
                Duel Room
              </span>
              <Badge tone="neutral">1v1 Room</Badge>
            </div>
            <h2 className="mt-2.5 text-lg font-bold text-white">Private or Open 1v1</h2>
            <p className="mt-1 text-xs leading-relaxed text-slate-400">
              Custom 1–6 problems, tags, rating range, and 10–180m timer. Share a 6-char room code or challenge directly.
            </p>
          </div>
          <Button
            variant="soft"
            size="md"
            onClick={() => setCreateMode({ mode: "DUEL", invite: "" })}
            className="mt-5 w-full"
          >
            <Swords className="h-4 w-4" aria-hidden="true" />
            Create Duel Room
          </Button>
        </Card>

        {/* Card 3: Battle Room */}
        <Card hover className="flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-sky-400">
                <Users className="h-4 w-4" aria-hidden="true" />
                Battle Room
              </span>
              <Badge tone="neutral">3–10 Players</Badge>
            </div>
            <h2 className="mt-2.5 text-lg font-bold text-white">Multi-Player Contest</h2>
            <p className="mt-1 text-xs leading-relaxed text-slate-400">
              Mini ICPC scoreboard, podium finish (1st/2nd/3rd), and optional pairwise Elo rating updates.
            </p>
          </div>
          <Button
            variant="soft"
            size="md"
            onClick={() => setCreateMode({ mode: "BATTLE", invite: "" })}
            className="mt-5 w-full"
          >
            <Users className="h-4 w-4" aria-hidden="true" />
            Create Battle Room
          </Button>
        </Card>

        {/* Card 4: Solo Practice */}
        <Card hover className="flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-sky-400">
                <Target className="h-4 w-4" aria-hidden="true" />
                Solo Practice
              </span>
              <Badge tone="neutral">Unrated • 1P</Badge>
            </div>
            <h2 className="mt-2.5 text-lg font-bold text-white">Smart Profile Practice</h2>
            <p className="mt-1 text-xs leading-relaxed text-slate-400">
              Practice alone with smart profile-based defaults, weak topics, optional unlimited time, personal bests, and upsolve tracking.
            </p>
          </div>
          <Button
            variant="soft"
            size="md"
            onClick={() => setCreateMode({ mode: "SOLO", invite: "" })}
            className="mt-5 w-full"
          >
            <Target className="h-4 w-4" aria-hidden="true" />
            Start Solo Practice
          </Button>
        </Card>
      </div>

      {/* Join with code box */}
      <Card as="form" onSubmit={handleJoinCode} padding="sm" className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-white">Have a 6-character room code?</h3>
          <p className="text-xs text-slate-400">Join a friend&apos;s Duel Room or Battle Room (case-insensitive).</p>
        </div>
        <div className="flex w-full gap-2 sm:w-auto">
          <div className="relative flex-1 sm:w-40">
            <Hash
              className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500"
              aria-hidden="true"
            />
            <input
              type="text"
              maxLength={8}
              value={joinCode}
              onChange={(e) => setJoinCode(e.target.value.toUpperCase())}
              placeholder="e.g. K7M2XP"
              aria-label="Enter room code"
              className="w-full rounded-xl border border-slate-700 bg-slate-950 py-2 pl-8 pr-3 font-mono text-sm uppercase tracking-widest text-white placeholder-slate-500 focus:border-sky-400 focus:outline-none"
            />
          </div>
          <Button type="submit" variant="primary" size="md">
            Join Room
          </Button>
        </div>
      </Card>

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
      <div className="flex flex-wrap gap-2 border-b border-slate-800 pb-3" role="tablist" aria-label="Arena sections">
        {[
          { id: "open", icon: DoorOpen, label: `Open Rooms (${openRooms.length})` },
          { id: "live", icon: Radio, label: `Live Now (${liveRooms.length + liveDuels.length})` },
          { id: "my", icon: Inbox, label: `My Invites & Games (${inviteCount})` },
          { id: "discover", icon: Compass, label: `Discover Players (${students.length})` },
        ].map((tab) => {
          const TabIcon = tab.icon;
          const active = section === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setSection(tab.id)}
              className={`inline-flex items-center gap-1.5 rounded-xl border px-3.5 py-2 text-sm font-semibold transition duration-150 ${
                active
                  ? "border-sky-500/40 bg-sky-500/15 text-sky-300"
                  : "border-transparent text-slate-400 hover:bg-slate-900 hover:text-white"
              }`}
            >
              <TabIcon className="h-4 w-4" aria-hidden="true" />
              <span>{tab.label}</span>
            </button>
          );
        })}
      </div>

      {/* OPEN ROOMS */}
      {section === "open" &&
        (arenaLoading ? (
          <CardsSkeleton count={2} cols="sm:grid-cols-2" />
        ) : openRooms.length === 0 ? (
          <EmptyState
            icon={DoorOpen}
            title="No public rooms open right now"
            description="Create a public Duel Room or Battle Room, or start an instant Quick Match."
            action={
              <Button variant="soft" size="sm" onClick={() => setCreateMode({ mode: "DUEL", invite: "" })}>
                Create Duel Room
              </Button>
            }
          />
        ) : (
          <div className="space-y-3">
            {openRooms.map((r) => (
              <Card key={r.id} hover padding="sm" className="flex flex-wrap items-center justify-between gap-4">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2 text-sm font-semibold text-white">
                    <span className="font-mono text-sky-400">{r.code}</span>
                    <Badge tone="sky">{r.mode.replace("_", " ")}</Badge>
                    <span className="text-slate-300">hosted by @{r.host_username}</span>
                  </div>
                  <p className="text-xs text-slate-400">
                    {r.platform.toUpperCase()} • {r.problem_count} problem(s) • {r.duration_minutes}m •{" "}
                    {r.players.length}/{r.max_players} players • {r.is_rated ? "Rated" : "Unrated"}
                  </p>
                </div>
                <Button variant="primary" size="sm" onClick={() => joinRoomDirect(r.code)}>
                  Join Room
                </Button>
              </Card>
            ))}
          </div>
        ))}

      {/* LIVE NOW */}
      {section === "live" &&
        (arenaLoading ? (
          <CardsSkeleton count={2} cols="sm:grid-cols-2" />
        ) : liveRooms.length === 0 && liveDuels.length === 0 ? (
          <EmptyState
            icon={Radio}
            title="No live matches right now"
            description="Start a Quick Match, Duel Room, or Battle Room and spectators can follow along live."
            action={
              <Button variant="primary" size="sm" onClick={startQuickMatch}>
                Start a Quick Match
              </Button>
            }
          />
        ) : (
          <div className="space-y-3">
            {liveRooms.map((r) => (
              <Card key={`room-${r.id}`} hover padding="sm" className="flex flex-wrap items-center justify-between gap-3">
                <div className="space-y-1">
                  <p className="text-sm font-semibold text-white">
                    {r.mode.replace("_", " ")} <span className="font-mono text-sky-400">({r.code})</span> •{" "}
                    {r.players.length} players
                  </p>
                  <p className="text-xs text-slate-400">
                    {r.platform.toUpperCase()} • {r.status} •{" "}
                    {r.end_time ? `Ends ${formatIST(r.end_time)}` : "Ready Check"}
                  </p>
                </div>
                <Link to={`/room/${r.code}`} className={buttonClass("soft", "sm")}>
                  <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                  Spectate
                </Link>
              </Card>
            ))}
            {liveDuels.map((d) => (
              <Card key={`duel-${d.id}`} hover padding="sm" className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="text-sm font-semibold text-white">
                    @{d.challenger?.username} vs @{d.opponent?.username}
                  </p>
                  <p className="text-xs text-slate-400">
                    {d.platform.toUpperCase()} • {d.status}
                  </p>
                </div>
                <Link to={`/duels/${d.id}`} className={buttonClass("soft", "sm")}>
                  <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                  Spectate
                </Link>
              </Card>
            ))}
          </div>
        ))}

      {/* MY INVITATIONS & GAMES */}
      {section === "my" && (
        <div className="space-y-6">
          <div className="space-y-3">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Incoming Duel Room Invitations ({inviteCount})
            </h3>
            {inviteCount === 0 ? (
              <EmptyState
                icon={Inbox}
                title="No pending Duel Room invitations"
                description="Invitations from friends or rivals will show up here for 10 minutes."
              />
            ) : (
              <div className="space-y-2.5">
                {myRooms.incoming_invites.map((r) => (
                  <Card key={r.id} variant="accent" padding="sm" className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <p className="text-sm font-semibold text-white">
                        Invite from @{r.host_username} • Room <span className="font-mono text-sky-300">{r.code}</span>
                      </p>
                      <p className="text-xs text-slate-300">
                        {r.platform.toUpperCase()} • {r.problem_count} problem(s) • {r.duration_minutes}m •{" "}
                        {r.is_rated ? "Rated" : "Unrated"}
                      </p>
                    </div>
                    <div className="flex gap-2">
                      <Button variant="primary" size="sm" onClick={() => joinRoomDirect(r.code)}>
                        Accept &amp; Join
                      </Button>
                      <Button variant="dangerOutline" size="sm" onClick={() => declineInvite(r.code)}>
                        Decline
                      </Button>
                    </div>
                  </Card>
                ))}
              </div>
            )}
          </div>

          <div className="space-y-3">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Recent Room &amp; Practice History ({myRooms.history.length})
            </h3>
            {myRooms.history.length === 0 ? (
              <EmptyState
                icon={Sparkles}
                title="No completed sessions yet"
                description="Finish a Duel Room, Battle Room, Quick Match, or Solo Practice session to see it here."
              />
            ) : (
              <div className="space-y-2">
                {myRooms.history.map((r) => (
                  <Link key={r.id} to={`/room/${r.code}`} className="block">
                    <Card hover padding="sm" className="flex items-center justify-between text-xs">
                      <span>
                        <strong className="text-white">
                          {r.mode === "SOLO" ? "SOLO PRACTICE" : r.mode.replace("_", " ")} ({r.code})
                        </strong>{" "}
                        • {r.platform.toUpperCase()} • {r.players.length}p
                      </span>
                      <Badge tone={r.status === "FINISHED" ? "solved" : "neutral"}>{r.status}</Badge>
                    </Card>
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
          <Card padding="sm" className="grid gap-3 sm:grid-cols-4 lg:grid-cols-7">
            <div className="relative sm:col-span-2">
              <Search
                className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500"
                aria-hidden="true"
              />
              <input
                type="text"
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder="Search name / handle"
                className="w-full rounded-xl border border-slate-700 bg-slate-950 py-1.5 pl-8 pr-3 text-xs text-white placeholder-slate-500 focus:border-sky-400 focus:outline-none"
              />
            </div>
            <input
              type="text"
              value={institute}
              onChange={(e) => setInstitute(e.target.value)}
              placeholder="Institute / College"
              className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white placeholder-slate-500 focus:border-sky-400 focus:outline-none"
            />
            <input
              type="text"
              value={country}
              onChange={(e) => setCountry(e.target.value)}
              placeholder="Country"
              className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white placeholder-slate-500 focus:border-sky-400 focus:outline-none"
            />
            <input
              type="number"
              value={cfMin}
              onChange={(e) => setCfMin(e.target.value)}
              placeholder="CF Min"
              className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white placeholder-slate-500 focus:border-sky-400 focus:outline-none"
            />
            <input
              type="number"
              value={cfMax}
              onChange={(e) => setCfMax(e.target.value)}
              placeholder="CF Max"
              className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white placeholder-slate-500 focus:border-sky-400 focus:outline-none"
            />
            <div className="flex gap-1.5">
              <input
                type="number"
                value={duelMin}
                onChange={(e) => setDuelMin(e.target.value)}
                placeholder="Elo Min"
                className="w-1/2 rounded-xl border border-slate-700 bg-slate-950 px-2 py-1.5 text-xs text-white placeholder-slate-500 focus:border-sky-400 focus:outline-none"
              />
              <input
                type="number"
                value={duelMax}
                onChange={(e) => setDuelMax(e.target.value)}
                placeholder="Elo Max"
                className="w-1/2 rounded-xl border border-slate-700 bg-slate-950 px-2 py-1.5 text-xs text-white placeholder-slate-500 focus:border-sky-400 focus:outline-none"
              />
            </div>
          </Card>

          {discoverLoading ? (
            <CardsSkeleton count={3} cols="sm:grid-cols-2 lg:grid-cols-3" />
          ) : students.length === 0 ? (
            <EmptyState
              icon={Compass}
              title="No players match your filters"
              description="Try clearing institute, country, or rating filters."
              action={
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => {
                    setQ("");
                    setInstitute("");
                    setCountry("");
                    setCfMin("");
                    setCfMax("");
                    setDuelMin("");
                    setDuelMax("");
                  }}
                >
                  Reset Filters
                </Button>
              }
            />
          ) : (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {students.map((s) => (
                <Card key={s.id} hover padding="md" className="flex flex-col justify-between">
                  <div>
                    <div className="flex items-start gap-3">
                      <Avatar user={s} size="md" />
                      <div className="min-w-0 flex-1">
                        <Link to={`/u/${s.username}`} className="block truncate font-semibold text-white hover:text-sky-400">
                          {s.full_name}
                        </Link>
                        <p className="truncate text-xs text-slate-400">
                          @{s.username}
                          {s.institute ? ` • ${s.institute}` : ""}
                          {s.country ? ` • ${s.country}` : ""}
                        </p>
                      </div>
                    </div>
                    <div className="mt-4 grid grid-cols-3 gap-2 rounded-xl border border-slate-800 bg-slate-950/60 p-2.5 text-center text-xs">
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
                    <p className="mt-2.5 text-[11px] text-slate-500">
                      Last seen: {s.last_seen_at ? formatIST(s.last_seen_at) : "—"}
                    </p>
                  </div>
                  <div className="mt-4 flex gap-2">
                    <Button
                      variant="primary"
                      size="sm"
                      onClick={() => setCreateMode({ mode: "DUEL", invite: s.username })}
                      className="flex-1"
                    >
                      <Swords className="h-3.5 w-3.5" aria-hidden="true" />
                      Challenge
                    </Button>
                    <Link to={`/u/${s.username}`} className={buttonClass("secondary", "sm")}>
                      Profile
                    </Link>
                  </div>
                </Card>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
