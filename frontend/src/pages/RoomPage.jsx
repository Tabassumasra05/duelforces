// Room Lobby + Live Match + Solo Practice + Standings page (/room/:code).

import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  AlertCircle,
  AlertTriangle,
  Award,
  Check,
  Clock,
  Copy,
  ExternalLink,
  Flag,
  Link2,
  Play,
  RefreshCw,
  RotateCcw,
  Settings2,
  StopCircle,
  Trophy,
  UserMinus,
  Users,
} from "lucide-react";
import { api } from "../api/client";
import Avatar from "../components/Avatar";
import MatchOverModal from "../components/MatchOverModal";
import RoomForm from "../components/RoomForm";
import Badge from "../components/ui/Badge";
import Button, { buttonClass } from "../components/ui/Button";
import Card from "../components/ui/Card";
import { ProfileSkeleton } from "../components/ui/Skeleton";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { formatIST, parseUtcDate } from "../utils/time";

function formatMmSs(totalSeconds) {
  if (totalSeconds === null || totalSeconds === undefined) return "—";
  const s = Math.max(0, Math.floor(totalSeconds));
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return `${String(m).padStart(2, "0")}:${String(rem).padStart(2, "0")}`;
}

export default function RoomPage() {
  const { code } = useParams();
  const { user } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();

  const [room, setRoom] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [actionErr, setActionErr] = useState("");
  const [missingPlatform, setMissingPlatform] = useState(null);
  const [editingSettings, setEditingSettings] = useState(false);
  const [busy, setBusy] = useState(false);
  const [nowMs, setNowMs] = useState(Date.now());
  const [refreshingPlayer, setRefreshingPlayer] = useState(null);
  const [playerCooldowns, setPlayerCooldowns] = useState({});
  const [showResultModal, setShowResultModal] = useState(false);
  const [rematchBusy, setRematchBusy] = useState(false);
  const [rematchErr, setRematchErr] = useState("");
  const roomStateRef = useRef(null);
  roomStateRef.current = room;

  const mergeRoomDelta = useCallback((deltaPayload) => {
    setRoom((prev) => {
      if (!prev) return prev;
      const pMap = new Map((deltaPayload.players || []).map((u) => [u.user_id, u]));
      return {
        ...prev,
        version: deltaPayload.version,
        status: deltaPayload.status,
        platform_error: deltaPayload.platform_error ?? null,
        players: prev.players.map((p) => {
          const upd = pMap.get(p.user.id);
          if (!upd) return p;
          return {
            ...p,
            gave_up: upd.gave_up,
            total_solved: upd.total_solved,
            total_solve_seconds: upd.total_solve_seconds,
            final_rank: upd.final_rank,
          };
        }),
        problems: prev.problems.map((prob) => {
          const statuses = deltaPayload.problem_statuses?.[String(prob.id)];
          return statuses ? { ...prob, statuses } : prob;
        }),
      };
    });
  }, []);

  const loadRoom = useCallback(
    async (useDelta = false) => {
      try {
        const cur = roomStateRef.current;
        let path = `/api/rooms/${code}`;
        if (useDelta && cur?.version) {
          const params = new URLSearchParams({ version: cur.version, known_status: cur.status });
          path = `${path}?${params.toString()}`;
        }
        const data = await api.get(path);
        if (data?.unchanged) {
          setError("");
          return;
        }
        if (data?.delta) {
          mergeRoomDelta(data);
        } else {
          setRoom(data);
        }
        setError("");
      } catch (err) {
        setError(err.message || "Room not found.");
      } finally {
        setLoading(false);
      }
    },
    [code, mergeRoomDelta]
  );

  const refreshPlayer = useCallback(
    async (username) => {
      const key = username.toLowerCase();
      const until = playerCooldowns[key] || 0;
      if (Date.now() < until || refreshingPlayer === key) return;
      setRefreshingPlayer(key);
      try {
        const updated = await api.post(`/api/rooms/${code}/players/${encodeURIComponent(username)}/refresh`);
        setRoom(updated);
        setPlayerCooldowns((prev) => ({ ...prev, [key]: Date.now() + 20000 }));
      } catch (err) {
        setActionErr(err.message || "Could not refresh player.");
      } finally {
        setRefreshingPlayer(null);
      }
    },
    [code, playerCooldowns, refreshingPlayer]
  );

  useEffect(() => {
    loadRoom(false);
  }, [loadRoom]);

  // Poll every 5 seconds while match is active/pending so all players see results promptly.
  useEffect(() => {
    if (!room) return;
    if (
      room.status !== "WAITING" &&
      room.status !== "READY_CHECK" &&
      room.status !== "LIVE" &&
      room.status !== "FINALIZING"
    ) {
      return;
    }
    const t = setInterval(() => loadRoom(true), 5000);
    return () => clearInterval(t);
  }, [room?.status, loadRoom]);

  // Trigger a quick per-player check when returning to the browser tab (20s cooldown per player).
  useEffect(() => {
    const onVisible = () => {
      if (document.visibilityState !== "visible") return;
      const cur = roomStateRef.current;
      if (!cur || !user) return;
      const mine = cur.players?.find((p) => p.user.id === user.id && !p.gave_up);
      if (mine && (cur.status === "LIVE" || cur.status === "FINALIZING")) {
        refreshPlayer(mine.user.username);
      }
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => document.removeEventListener("visibilitychange", onVisible);
  }, [user, refreshPlayer]);

  // Show Match Over popup once per participant for multiplayer games (Solo uses inline result screen).
  useEffect(() => {
    if (!room || room.status !== "FINISHED" || room.mode === "SOLO" || !user?.id) return;
    const isMine = room.players?.some((p) => p.user.id === user.id);
    if (!isMine) return;
    const seenKey = `df_seen_result_${user.id}_room_${room.code}`;
    if (!localStorage.getItem(seenKey)) {
      localStorage.setItem(seenKey, "1");
      setShowResultModal(true);
    }
  }, [room?.status, room?.mode, room?.code, room?.players, user?.id]);

  // Local 1-second timer tick.
  useEffect(() => {
    if (
      !room ||
      (room.status !== "WAITING" && room.status !== "READY_CHECK" && room.status !== "LIVE")
    ) {
      return;
    }
    const t = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(t);
  }, [room?.status]);

  const runAction = async (fn) => {
    setActionErr("");
    setMissingPlatform(null);
    setBusy(true);
    try {
      const updated = await fn();
      setRoom(updated);
      return updated;
    } catch (err) {
      setActionErr(err.message || "Action failed.");
      setMissingPlatform(err.missing_platform || null);
      return null;
    } finally {
      setBusy(false);
    }
  };

  const copyText = async (text, label) => {
    try {
      await navigator.clipboard.writeText(text);
      toast.success(`${label} copied to clipboard.`);
    } catch {
      toast.info(`${label}: ${text}`);
    }
  };

  if (loading) {
    return <ProfileSkeleton />;
  }

  if (error || !room) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-12">
        <Card variant="danger" className="flex items-center gap-3 text-sm text-red-300">
          <AlertCircle className="h-5 w-5 shrink-0" aria-hidden="true" />
          <span>{error || "Room not found."}</span>
        </Card>
      </div>
    );
  }

  const myPlayer = room.players.find((p) => p.user.id === user?.id);
  const isSolo = room.mode === "SOLO";
  const isHost = room.host_id === user?.id;
  const minNeeded = room.mode === "BATTLE" ? 3 : isSolo ? 1 : 2;
  const maxRerolls = room.max_rerolls || (isSolo ? 3 : 2);

  const deadlineStr =
    room.status === "LIVE"
      ? room.end_time
      : room.status === "READY_CHECK"
      ? isSolo
        ? room.expires_at
        : room.ready_deadline
      : room.status === "WAITING"
      ? room.expires_at
      : null;

  const secondsLeft = deadlineStr
    ? Math.max(0, Math.floor((parseUtcDate(deadlineStr).getTime() - nowMs) / 1000))
    : 0;

  const elapsedSeconds =
    room.status === "LIVE" && room.start_time
      ? Math.max(0, Math.floor((nowMs - parseUtcDate(room.start_time).getTime()) / 1000))
      : room.start_time && room.ended_at
      ? Math.max(
          0,
          Math.floor((parseUtcDate(room.ended_at).getTime() - parseUtcDate(room.start_time).getTime()) / 1000)
        )
      : myPlayer?.total_solve_seconds || 0;
  const soloElapsedMinutes = Math.max(1, Math.round(elapsedSeconds / 60));

  const shareUrl = `${window.location.origin}/room/${room.code}`;
  const podium = room.status === "FINISHED" ? room.players.slice(0, 3) : [];
  const rankOnes = room.status === "FINISHED" ? room.players.filter((p) => p.final_rank === 1) : [];
  const isDraw = room.status === "FINISHED" && rankOnes.length > 1;
  const soloWinner = room.status === "FINISHED" && rankOnes.length === 1 ? rankOnes[0] : null;
  const matchOverLabel =
    room.status === "FINISHED"
      ? isSolo
        ? "Practice Complete"
        : isDraw
        ? "Match Over • Draw"
        : soloWinner
        ? `Match Over • @${soloWinner.user.username} won`
        : "Match Over"
      : room.status;

  const myLiveIndex = myPlayer ? room.players.findIndex((p) => p.user.id === myPlayer.user.id) : -1;
  const myLiveRank = myLiveIndex >= 0 ? myLiveIndex + 1 : null;
  const isOneVOne = room.mode === "DUEL" || room.mode === "QUICK_MATCH";
  const opponentPlayer = isOneVOne && myPlayer ? room.players.find((p) => p.user.id !== myPlayer.user.id) : null;
  const myEarnedBadges = (room.new_badges || []).filter((b) => b.user_id === user?.id);

  const handleRoomRematch = async () => {
    setRematchErr("");
    setRematchBusy(true);
    try {
      const nextRoom = await api.post(`/api/rooms/${room.code}/rematch`);
      setShowResultModal(false);
      toast.success(isSolo ? "New practice set ready!" : "Rematch created!");
      navigate(`/room/${nextRoom.code}`);
    } catch (err) {
      setRematchErr(err.message || "Could not start rematch.");
    } finally {
      setRematchBusy(false);
    }
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      <MatchOverModal
        open={showResultModal && room.status === "FINISHED" && Boolean(myPlayer)}
        mode={room.mode}
        isDraw={isDraw}
        isWinner={Boolean(myPlayer && myPlayer.final_rank === 1 && !isDraw)}
        myRank={myPlayer?.final_rank ?? null}
        totalPlayers={room.players.length}
        opponentName={opponentPlayer?.user?.username ?? null}
        solvedCount={myPlayer?.total_solved ?? 0}
        problemCount={room.problem_count}
        solveSeconds={myPlayer?.total_solve_seconds ?? 0}
        ratingBefore={myPlayer?.rating_before ?? null}
        ratingAfter={myPlayer?.rating_after ?? null}
        isRated={room.is_rated}
        newBadges={myEarnedBadges}
        podium={podium.map((p) => ({
          username: p.user.username,
          rank: p.final_rank ?? 1,
          solved: p.total_solved,
          solveSeconds: p.total_solve_seconds,
        }))}
        onRematch={isOneVOne ? handleRoomRematch : null}
        rematchBusy={rematchBusy}
        rematchError={rematchErr}
        onNewGame={() => {
          setShowResultModal(false);
          navigate("/arena");
        }}
        onViewScoreboard={() => setShowResultModal(false)}
      />

      {actionErr && (
        <div className="flex flex-wrap items-center gap-2 rounded-xl border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-300">
          <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{actionErr}</span>
          {missingPlatform && user && (
            <Link to={`/u/${user.username}`} className="font-semibold text-sky-300 underline">
              Verify now →
            </Link>
          )}
        </div>
      )}

      {room.platform_error && (
        <div className="flex items-center gap-2 rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-xs text-amber-300">
          <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{room.platform_error} — retrying automatically on next check.</span>
        </div>
      )}

      {/* Room Header & Focused Match Timer */}
      <Card padding="md" className="flex flex-wrap items-center justify-between gap-4 border-sky-500/25">
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="sky" className="uppercase">
              {isSolo ? "SOLO PRACTICE" : room.mode.replace("_", " ")}
            </Badge>
            <Badge tone="neutral" className="uppercase">
              {room.platform}
            </Badge>
            <Badge tone="neutral">
              {room.is_rated ? "Rated" : "Unrated"} • {room.no_time_limit ? "No time limit" : `${room.duration_minutes}m`}
            </Badge>
            {!isSolo && <Badge tone="neutral">{room.is_public ? "Public" : "Private"}</Badge>}
            {!myPlayer && room.status === "LIVE" && <Badge tone="attempted">Spectating</Badge>}
          </div>

          {!isSolo && (
            <div className="flex flex-wrap items-center gap-2.5">
              <span className="rounded-xl border border-sky-500/40 bg-slate-950 px-4 py-1.5 font-mono text-2xl font-bold tracking-widest text-sky-400">
                {room.code}
              </span>
              <Button variant="secondary" size="sm" onClick={() => copyText(room.code, "Room code")}>
                <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                Copy Code
              </Button>
              <Button variant="secondary" size="sm" onClick={() => copyText(shareUrl, "Invite link")}>
                <Link2 className="h-3.5 w-3.5" aria-hidden="true" />
                Copy Link
              </Button>
            </div>
          )}
        </div>

        {/* Highlighted Timer Box */}
        <div className="flex items-center gap-2.5 rounded-2xl border border-sky-500/40 bg-slate-950 px-4 py-2.5 shadow-inner">
          <Clock className="h-5 w-5 text-sky-400" aria-hidden="true" />
          <span className="font-mono text-base font-bold tabular-nums text-white sm:text-lg">
            {room.status === "LIVE"
              ? room.no_time_limit
                ? `Elapsed: ${formatMmSs(elapsedSeconds)}`
                : `Time Left: ${formatMmSs(secondsLeft)}`
              : room.status === "FINALIZING"
              ? "Finalizing results..."
              : room.status === "READY_CHECK"
              ? isSolo
                ? `Preview (${room.problem_count} problem${room.problem_count > 1 ? "s" : ""})`
                : `Ready Check: ${formatMmSs(secondsLeft)}`
              : room.status === "WAITING"
              ? `Lobby (${room.players.length}/${room.max_players}) • ${formatMmSs(secondsLeft)}`
              : matchOverLabel}
          </span>
        </div>
      </Card>

      {/* WAITING LOBBY */}
      {room.status === "WAITING" && (
        <div className="space-y-6">
          {editingSettings && isHost && (
            <RoomForm
              existingRoom={room}
              onSuccess={(updated) => {
                setRoom(updated);
                setEditingSettings(false);
                toast.success("Room settings updated.");
              }}
              onCancel={() => setEditingSettings(false)}
            />
          )}

          <div className="grid gap-6 md:grid-cols-2">
            {/* Players list */}
            <Card className="space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="flex items-center gap-2 text-lg font-semibold text-white">
                  <Users className="h-5 w-5 text-sky-400" aria-hidden="true" />
                  Players ({room.players.length}/{room.max_players})
                </h2>
                <span className="text-xs text-slate-400">Need {minNeeded}+ to start</span>
              </div>
              <div className="space-y-2.5">
                {room.players.map((p) => (
                  <div
                    key={p.user.id}
                    className="flex items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-950/60 p-3"
                  >
                    <div className="flex items-center gap-3">
                      <Avatar user={p.user} size="sm" />
                      <div>
                        <Link to={`/u/${p.user.username}`} className="text-sm font-semibold text-white hover:text-sky-400">
                          @{p.user.username}
                        </Link>
                        <p className="text-xs text-slate-400">
                          Elo {p.user.duel_rating} {p.is_host ? "• Host" : ""}
                        </p>
                      </div>
                    </div>
                    {isHost && !p.is_host && (
                      <Button
                        variant="dangerOutline"
                        size="xs"
                        disabled={busy}
                        onClick={() => runAction(() => api.post(`/api/rooms/${room.code}/kick/${p.user.username}`))}
                      >
                        <UserMinus className="h-3.5 w-3.5" aria-hidden="true" />
                        Kick
                      </Button>
                    )}
                  </div>
                ))}
              </div>
            </Card>

            {/* Settings summary + controls */}
            <Card className="space-y-4">
              <h2 className="flex items-center gap-2 text-lg font-semibold text-white">
                <Settings2 className="h-5 w-5 text-sky-400" aria-hidden="true" />
                Match Settings
              </h2>
              <div className="grid grid-cols-2 gap-3 rounded-xl border border-slate-800 bg-slate-950/60 p-4 text-xs text-slate-300">
                <div>
                  Platform: <strong className="uppercase text-white">{room.platform}</strong>
                </div>
                <div>
                  Problems: <strong className="text-white">{room.problem_count}</strong>
                </div>
                <div>
                  Duration: <strong className="text-white">{room.duration_minutes} mins</strong>
                </div>
                <div>
                  Mode: <strong className="text-white">{room.is_rated ? "Rated" : "Unrated"}</strong>
                </div>
                {room.cf_count > 0 && (
                  <div>
                    CF Rating:{" "}
                    <strong className="text-white">
                      {room.cf_min_rating}–{room.cf_max_rating}
                    </strong>
                  </div>
                )}
                {room.lc_count > 0 && (
                  <div>
                    LC Diffs: <strong className="text-white">{room.lc_difficulties.join(", ")}</strong>
                  </div>
                )}
                <div>
                  Include Tags: <strong className="text-white">{room.include_tags.join(", ") || "Any"}</strong>
                </div>
                <div>
                  Exclude Tags: <strong className="text-white">{room.exclude_tags.join(", ") || "None"}</strong>
                </div>
              </div>

              <div className="flex flex-wrap gap-2.5 pt-2">
                {!myPlayer ? (
                  <Button variant="primary" disabled={busy} onClick={() => runAction(() => api.post("/api/rooms/join", { code: room.code }))}>
                    Join Room
                  </Button>
                ) : (
                  <>
                    {isHost && (
                      <>
                        <Button
                          variant="primary"
                          disabled={busy || room.players.length < minNeeded}
                          onClick={() => runAction(() => api.post(`/api/rooms/${room.code}/start`))}
                        >
                          <Play className="h-4 w-4" aria-hidden="true" />
                          {busy ? "Selecting Problems..." : "Start Match"}
                        </Button>
                        <Button variant="secondary" size="sm" onClick={() => setEditingSettings((e) => !e)}>
                          <Settings2 className="h-3.5 w-3.5" aria-hidden="true" />
                          {editingSettings ? "Hide Settings" : "Change Settings"}
                        </Button>
                      </>
                    )}
                    <Button
                      variant="dangerOutline"
                      size="sm"
                      disabled={busy}
                      onClick={async () => {
                        const updated = await runAction(() => api.post(`/api/rooms/${room.code}/leave`));
                        if (updated) navigate("/arena");
                      }}
                    >
                      Leave Room
                    </Button>
                  </>
                )}
              </div>
            </Card>
          </div>
        </div>
      )}

      {/* READY CHECK / SOLO PREVIEW */}
      {room.status === "READY_CHECK" && (
        <Card variant="accent" className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-lg font-bold text-sky-300">
                {isSolo ? "Solo Practice — Review Problems" : "Ready Check — Review Problems"}
              </h2>
              <p className="mt-0.5 text-xs leading-relaxed text-slate-300">
                {isSolo
                  ? `Re-roll up to ${maxRerolls} problems (Codeforces or LeetCode), then click Start to begin your timer.`
                  : `Starts when everyone clicks Ready. Unready players are removed in ${formatMmSs(secondsLeft)}.`}
              </p>
            </div>
            {myPlayer && (
              <div className="flex gap-2">
                <Button
                  variant="primary"
                  disabled={busy || myPlayer.is_ready}
                  onClick={() => runAction(() => api.post(`/api/rooms/${room.code}/ready`))}
                >
                  {isSolo ? (
                    <>
                      <Play className="h-4 w-4" aria-hidden="true" />
                      Start
                    </>
                  ) : myPlayer.is_ready ? (
                    <>
                      <Check className="h-4 w-4" aria-hidden="true" />
                      Ready
                    </>
                  ) : (
                    "I'm Ready"
                  )}
                </Button>
                <Button
                  variant="dangerOutline"
                  size="sm"
                  disabled={busy}
                  onClick={async () => {
                    const u = await runAction(() => api.post(`/api/rooms/${room.code}/leave`));
                    if (u) navigate("/arena");
                  }}
                >
                  {isSolo ? "Cancel" : "Leave"}
                </Button>
              </div>
            )}
          </div>

          {!isSolo && (
            <div className="flex flex-wrap gap-2 text-xs">
              {room.players.map((p) => (
                <Badge key={p.user.id} tone={p.is_ready ? "solved" : "neutral"}>
                  @{p.user.username}: {p.is_ready ? "Ready" : "Waiting"}
                </Badge>
              ))}
            </div>
          )}
        </Card>
      )}

      {/* BATTLE ROOM FINISHED-PLAYER BANNER */}
      {room.status === "LIVE" && room.mode === "BATTLE" && myPlayer && !myPlayer.gave_up && myPlayer.total_solved >= room.problem_count && (
        <Card variant="success" padding="sm" className="text-sm text-emerald-200">
          <p className="font-semibold text-emerald-300">You finished! Waiting for others...</p>
          <p className="mt-0.5 text-xs text-slate-300">
            Current rank: #{myLiveRank} of {room.players.length} • Solve time: {formatMmSs(myPlayer.total_solve_seconds)}
          </p>
        </Card>
      )}

      {/* SPECTATOR RESULT BANNER */}
      {room.status === "FINISHED" && !myPlayer && (
        <Card variant="accent" padding="sm" className="text-center text-sm font-semibold text-sky-200">
          {isDraw
            ? "The duel ended in a draw!"
            : soloWinner
            ? `@${soloWinner.user.username} won the ${room.mode === "BATTLE" ? "battle" : "duel"}!`
            : "Match over!"}
        </Card>
      )}

      {/* FINALIZING RESULTS QUEUE STATE */}
      {room.status === "FINALIZING" && (
        <Card variant="accent" padding="sm" className="text-sm text-sky-200">
          <p className="font-semibold text-sky-300">Finalizing results...</p>
          <p className="mt-1 text-xs text-slate-300">
            Running final verification for every player. Results still use exact submission timestamps.
          </p>
        </Card>
      )}

      {/* FINISHED PODIUM & RESULT */}
      {(room.status === "FINISHED" || room.status === "CANCELLED") && (
        <Card className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-xl font-bold text-white">
                {room.status === "CANCELLED"
                  ? `${isSolo ? "Session" : "Room"} Cancelled${room.cancel_reason ? `: ${room.cancel_reason}` : ""}`
                  : isSolo
                  ? `Solved ${myPlayer?.total_solved || 0}/${room.problem_count} in ${soloElapsedMinutes} minute${
                      soloElapsedMinutes === 1 ? "" : "s"
                    }`
                  : room.mode === "BATTLE"
                  ? "Battle Room Final Standings"
                  : room.players.filter((p) => p.final_rank === 1).length > 1
                  ? "Match Ended in a Draw"
                  : `Winner: @${room.players.find((p) => p.final_rank === 1)?.user.username || ""}`}
              </h2>
              {isSolo && room.status === "FINISHED" && (
                <p className="mt-1 text-xs text-slate-400">
                  Session duration: {formatMmSs(elapsedSeconds)} • Any unsolved problems were added to your Upsolve List.
                </p>
              )}
            </div>

            {isSolo && (
              <div className="flex flex-wrap gap-2">
                {myPlayer && (
                  <Button variant="primary" size="sm" disabled={rematchBusy} onClick={handleRoomRematch}>
                    <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                    {rematchBusy ? "Preparing..." : "Practice Again"}
                  </Button>
                )}
                <Button variant="secondary" size="sm" onClick={() => navigate("/arena")}>
                  Back to Arena
                </Button>
              </div>
            )}
          </div>

          {rematchErr && isSolo && <p className="text-xs text-red-400">{rematchErr}</p>}

          {isSolo && (room.new_personal_bests || []).length > 0 && (
            <div className="flex flex-wrap gap-2">
              {room.new_personal_bests.map((pb, idx) => (
                <Badge key={`${pb.platform}-${pb.bucket}-${idx}`} tone="gold" className="px-3 py-1">
                  <Trophy className="h-3.5 w-3.5" aria-hidden="true" />
                  {pb.message} ({formatMmSs(pb.solve_seconds)})
                </Badge>
              ))}
            </div>
          )}

          {room.status === "FINISHED" && room.mode === "BATTLE" && podium.length >= 3 && (
            <div className="grid gap-3 sm:grid-cols-3">
              {podium.map((p, idx) => (
                <div
                  key={p.user.id}
                  className={`rounded-2xl border p-4 text-center ${
                    idx === 0
                      ? "border-amber-400/50 bg-amber-500/10"
                      : idx === 1
                      ? "border-slate-400/40 bg-slate-800/60"
                      : "border-orange-500/40 bg-orange-500/10"
                  }`}
                >
                  <p className="text-xs font-bold uppercase text-slate-400">
                    {p.final_rank === 1 ? "1st Place" : p.final_rank === 2 ? "2nd Place" : "3rd Place"}
                  </p>
                  <p className="mt-1 text-lg font-bold text-white">@{p.user.username}</p>
                  <p className="text-xs text-sky-400">
                    {p.total_solved}/{room.problem_count} solved • {formatMmSs(p.total_solve_seconds)}
                  </p>
                </div>
              ))}
            </div>
          )}

          {(room.new_badges || []).length > 0 && (
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-semibold text-sky-400">New Badges Earned:</span>
              {Array.from(new Map(room.new_badges.map((b) => [b.slug, b])).values()).map((b) => (
                <Badge key={b.slug} tone="sky">
                  <Award className="h-3.5 w-3.5" aria-hidden="true" />
                  {b.name}
                </Badge>
              ))}
            </div>
          )}
        </Card>
      )}

      {/* MINI-ICPC LIVE SCOREBOARD & STANDINGS */}
      {(room.status === "LIVE" || room.status === "FINALIZING" || room.status === "FINISHED") && (
        <Card className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-lg font-semibold text-white">
              {room.status === "LIVE"
                ? isSolo
                  ? "Practice Progress"
                  : "Live Scoreboard"
                : room.status === "FINALIZING"
                ? "Finalizing Results..."
                : isSolo
                ? "Problem Breakdown"
                : "Final Scoreboard"}
            </h2>
            {room.status === "LIVE" && myPlayer && !myPlayer.gave_up && (
              <Button
                variant={isSolo ? "secondary" : "dangerOutline"}
                size="sm"
                disabled={busy}
                onClick={() => {
                  const prompt = isSolo
                    ? "End this practice session early? Unsolved problems will be saved to your Upsolve List."
                    : "Give up this match?";
                  if (window.confirm(prompt)) {
                    runAction(() => api.post(`/api/rooms/${room.code}/give-up`));
                  }
                }}
              >
                {isSolo ? (
                  <>
                    <StopCircle className="h-3.5 w-3.5 text-amber-400" aria-hidden="true" />
                    End Practice
                  </>
                ) : (
                  <>
                    <Flag className="h-3.5 w-3.5" aria-hidden="true" />
                    Give Up
                  </>
                )}
              </Button>
            )}
          </div>

          <div className="max-h-[420px] overflow-auto rounded-xl border border-slate-800">
            <table className="w-full text-left text-xs sm:text-sm">
              <thead className="sticky top-0 z-10 border-b border-slate-800 bg-slate-950 text-xs uppercase text-slate-400">
                <tr>
                  <th className="px-3 py-2.5">#</th>
                  <th className="px-3 py-2.5">Player</th>
                  <th className="px-3 py-2.5">Solved</th>
                  <th className="px-3 py-2.5">Time</th>
                  {room.problems.map((prob, idx) => (
                    <th key={prob.id} className="px-3 py-2.5">
                      P{idx + 1}
                    </th>
                  ))}
                  {room.status === "FINISHED" && room.is_rated && <th className="px-3 py-2.5">Elo</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {room.players.map((p, idx) => {
                  const delta =
                    p.rating_after !== null && p.rating_before !== null ? p.rating_after - p.rating_before : null;
                  const isMe = p.user.id === user?.id;
                  const coolingDown =
                    refreshingPlayer === p.user.username.toLowerCase() ||
                    (playerCooldowns[p.user.username.toLowerCase()] || 0) > nowMs;
                  return (
                    <tr
                      key={p.user.id}
                      className={isMe ? "bg-sky-500/10" : "even:bg-slate-950/40"}
                    >
                      <td className="px-3 py-3 font-bold text-slate-300">{p.final_rank ?? idx + 1}</td>
                      <td className="px-3 py-3">
                        <Link to={`/u/${p.user.username}`} className="font-semibold text-white hover:text-sky-400">
                          @{p.user.username}
                        </Link>
                        {p.gave_up && <span className="ml-1.5 text-[11px] text-red-400">(Gave up)</span>}
                      </td>
                      <td className="px-3 py-3 font-bold text-sky-400">
                        <span className="tabular-nums">
                          {p.total_solved}/{room.problem_count}
                        </span>
                        {room.status === "LIVE" && !p.gave_up && (
                          <button
                            type="button"
                            title={`Refresh @${p.user.username} status`}
                            aria-label={`Refresh ${p.user.username}`}
                            disabled={coolingDown}
                            onClick={() => refreshPlayer(p.user.username)}
                            className="ml-1.5 inline-flex h-6 w-6 items-center justify-center rounded-lg text-slate-300 transition duration-150 hover:bg-slate-800 hover:text-sky-400 disabled:opacity-30"
                          >
                            <RefreshCw
                              className={`h-3.5 w-3.5 ${
                                refreshingPlayer === p.user.username.toLowerCase() ? "animate-spin" : ""
                              }`}
                              aria-hidden="true"
                            />
                          </button>
                        )}
                      </td>
                      <td className="px-3 py-3 font-mono tabular-nums text-slate-300">
                        {formatMmSs(p.total_solve_seconds)}
                      </td>
                      {room.problems.map((prob) => {
                        const cell = prob.statuses?.[String(p.user.id)] || { status: "not_tried" };
                        return (
                          <td key={prob.id} className="px-3 py-3 text-xs">
                            {cell.status === "solved" ? (
                              <Badge tone="solved" className="font-mono tabular-nums">
                                {formatMmSs(cell.solve_seconds)}
                              </Badge>
                            ) : cell.status === "attempted" ? (
                              <Badge tone="attempted">Attempted</Badge>
                            ) : (
                              <span className="text-slate-500">Not tried</span>
                            )}
                          </td>
                        );
                      })}
                      {room.status === "FINISHED" && room.is_rated && (
                        <td className="px-3 py-3 text-xs">
                          {p.rating_before} → <strong>{p.rating_after}</strong>{" "}
                          {delta !== null && (
                            <span className={delta >= 0 ? "text-emerald-400" : "text-red-400"}>
                              ({delta >= 0 ? "+" : ""}
                              {delta})
                            </span>
                          )}
                        </td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* PROBLEMS LIST */}
      {room.problems.length > 0 && (
        <Card className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-lg font-semibold text-white">Problems</h2>
            {room.lc_count > 0 && (
              <span className="text-xs text-amber-300">
                Unsolved check is partial on LeetCode; use Re-roll if you already solved it.
              </span>
            )}
          </div>
          <div className="space-y-2.5">
            {room.problems.map((p, idx) => (
              <div
                key={p.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-950/60 px-4 py-3 text-sm transition duration-150 hover:border-slate-700"
              >
                <div className="flex flex-wrap items-center gap-2.5">
                  <Badge tone="neutral" className="font-mono">
                    P{idx + 1}
                  </Badge>
                  <a
                    href={p.url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1.5 font-medium text-sky-400 hover:underline"
                  >
                    <span>{p.title}</span>
                    <ExternalLink className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  </a>
                  <Badge tone="neutral" className="uppercase">
                    {p.platform}
                  </Badge>
                  <Badge tone="sky">{p.difficulty_label}</Badge>
                </div>
                {room.status === "READY_CHECK" &&
                  myPlayer &&
                  myPlayer.rerolls_used < maxRerolls &&
                  (isSolo || p.platform === "leetcode") && (
                    <Button
                      variant="soft"
                      size="xs"
                      disabled={busy}
                      onClick={() => runAction(() => api.post(`/api/rooms/${room.code}/reroll`, { room_problem_id: p.id }))}
                    >
                      <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                      Re-roll ({maxRerolls - myPlayer.rerolls_used} left)
                    </Button>
                  )}
              </div>
            ))}
          </div>
          {room.start_time && room.end_time && (
            <p className="text-xs text-slate-400">
              Started: {formatIST(room.start_time)} • Ends: {formatIST(room.end_time)}
            </p>
          )}
        </Card>
      )}
    </div>
  );
}
