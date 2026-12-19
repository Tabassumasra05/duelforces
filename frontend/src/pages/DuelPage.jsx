// Live 1v1 Duel page: pending invite, READY_CHECK + LC re-roll, active polling (5s), spectate, and results.

import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  AlertCircle,
  AlertTriangle,
  Award,
  Check,
  Clock,
  ExternalLink,
  Flag,
  RefreshCw,
  RotateCcw,
} from "lucide-react";
import { api } from "../api/client";
import Avatar from "../components/Avatar";
import MatchOverModal from "../components/MatchOverModal";
import Badge from "../components/ui/Badge";
import Button from "../components/ui/Button";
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

export default function DuelPage() {
  const { duelId } = useParams();
  const { user } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();

  const [duel, setDuel] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [actionErr, setActionErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [nowMs, setNowMs] = useState(Date.now());
  const [refreshingPlayer, setRefreshingPlayer] = useState(null);
  const [playerCooldowns, setPlayerCooldowns] = useState({});
  const [showResultModal, setShowResultModal] = useState(false);
  const duelStateRef = useRef(null);
  duelStateRef.current = duel;

  const mergeDuelDelta = useCallback((deltaPayload) => {
    setDuel((prev) => {
      if (!prev) return prev;
      const pMap = new Map((deltaPayload.problem_statuses || []).map((u) => [u.id, u]));
      return {
        ...prev,
        version: deltaPayload.version,
        status: deltaPayload.status,
        platform_error: deltaPayload.platform_error ?? null,
        scoreboard: deltaPayload.scoreboard || prev.scoreboard,
        problems: prev.problems.map((p) => {
          const upd = pMap.get(p.id);
          return upd ? { ...p, ...upd } : p;
        }),
      };
    });
  }, []);

  const loadDuel = useCallback(
    async (useDelta = false) => {
      try {
        const cur = duelStateRef.current;
        let path = `/api/duels/${duelId}`;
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
          mergeDuelDelta(data);
        } else {
          setDuel(data);
        }
        setError("");
      } catch (err) {
        setError(err.message || "Could not load duel.");
      } finally {
        setLoading(false);
      }
    },
    [duelId, mergeDuelDelta]
  );

  const refreshPlayer = useCallback(
    async (username) => {
      if (!username) return;
      const key = username.toLowerCase();
      const until = playerCooldowns[key] || 0;
      if (Date.now() < until || refreshingPlayer === key) return;
      setRefreshingPlayer(key);
      try {
        const updated = await api.post(`/api/duels/${duelId}/players/${encodeURIComponent(username)}/refresh`);
        setDuel(updated);
        setPlayerCooldowns((prev) => ({ ...prev, [key]: Date.now() + 20000 }));
      } catch (err) {
        setActionErr(err.message || "Could not refresh player.");
      } finally {
        setRefreshingPlayer(null);
      }
    },
    [duelId, playerCooldowns, refreshingPlayer]
  );

  useEffect(() => {
    loadDuel(false);
  }, [loadDuel]);

  // Poll every 5 seconds during ready_check, active, or finalizing so all players update quickly.
  useEffect(() => {
    if (!duel || (duel.status !== "ready_check" && duel.status !== "active" && duel.status !== "finalizing")) return;
    const interval = setInterval(() => loadDuel(true), 5000);
    return () => clearInterval(interval);
  }, [duel?.status, loadDuel]);

  // Quick check for the current player when browser tab becomes visible again (20s limit).
  useEffect(() => {
    const onVisible = () => {
      if (document.visibilityState !== "visible") return;
      const cur = duelStateRef.current;
      if (!cur || !user) return;
      const participating = user.id === cur.challenger?.id || user.id === cur.opponent?.id;
      if (participating && (cur.status === "active" || cur.status === "finalizing")) {
        refreshPlayer(user.username);
      }
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => document.removeEventListener("visibilitychange", onVisible);
  }, [user, refreshPlayer]);

  // Show Match Over popup once per participant when duel completes.
  useEffect(() => {
    if (!duel || duel.status !== "completed" || !user?.id) return;
    const isPart = user.id === duel.challenger?.id || user.id === duel.opponent?.id;
    if (!isPart) return;
    const seenKey = `df_seen_result_${user.id}_duel_${duel.id}`;
    if (!localStorage.getItem(seenKey)) {
      localStorage.setItem(seenKey, "1");
      setShowResultModal(true);
    }
  }, [duel?.status, duel?.id, duel?.challenger?.id, duel?.opponent?.id, user?.id]);

  // Smooth 1-second local countdown tick.
  useEffect(() => {
    if (!duel || (duel.status !== "ready_check" && duel.status !== "active" && duel.status !== "pending")) return;
    const t = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(t);
  }, [duel?.status]);

  const runAction = async (fn) => {
    setActionErr("");
    setBusy(true);
    try {
      const updated = await fn();
      setDuel(updated);
    } catch (err) {
      setActionErr(err.message || "Action failed.");
    } finally {
      setBusy(false);
    }
  };

  if (loading) {
    return <ProfileSkeleton />;
  }

  if (error || !duel) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-12">
        <Card variant="danger" className="flex items-center gap-3 text-sm text-red-300">
          <AlertCircle className="h-5 w-5 shrink-0" aria-hidden="true" />
          <span>{error || "Duel not found."}</span>
        </Card>
      </div>
    );
  }

  const isChallenger = user?.id === duel.challenger?.id;
  const isOpponent = user?.id === duel.opponent?.id;
  const isParticipant = isChallenger || isOpponent;
  const isSpectator = !isParticipant;

  const targetDeadlineStr =
    duel.status === "active"
      ? duel.end_time
      : duel.status === "ready_check"
      ? duel.ready_deadline
      : duel.status === "pending"
      ? duel.invite_expires_at
      : null;

  const secondsLeft = targetDeadlineStr
    ? Math.max(0, Math.floor((parseUtcDate(targetDeadlineStr).getTime() - nowMs) / 1000))
    : 0;

  const myRerollsLeft = isChallenger ? 2 - duel.challenger_rerolls : isOpponent ? 2 - duel.opponent_rerolls : 0;
  const myReady = isChallenger ? duel.challenger_ready : isOpponent ? duel.opponent_ready : false;

  const winnerUser =
    duel.status === "completed" && !duel.is_draw
      ? duel.winner_id === duel.challenger?.id
        ? duel.challenger
        : duel.opponent
      : null;
  const matchOverLabel =
    duel.status === "completed"
      ? duel.is_draw
        ? "Match Over • Draw"
        : winnerUser
        ? `Match Over • @${winnerUser.username} won`
        : "Match Over"
      : duel.status.toUpperCase();

  const mySolved = isChallenger ? duel.scoreboard.challenger_solved : duel.scoreboard.opponent_solved;
  const myTime = isChallenger ? duel.scoreboard.challenger_total_seconds : duel.scoreboard.opponent_total_seconds;
  const myBefore = isChallenger ? duel.challenger_rating_before : duel.opponent_rating_before;
  const myAfter = isChallenger ? duel.challenger_rating_after : duel.opponent_rating_after;
  const oppUser = isChallenger ? duel.opponent : duel.challenger;
  const myBadges = (duel.new_badges || []).filter((b) => b.user_id === user?.id);

  const handleRematch = async () => {
    setActionErr("");
    setBusy(true);
    try {
      const next = await api.post(`/api/duels/${duel.id}/rematch`);
      setShowResultModal(false);
      toast.success("Rematch created!");
      navigate(`/duels/${next.id}`);
    } catch (err) {
      setActionErr(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6 px-4 py-8">
      <MatchOverModal
        open={showResultModal && duel.status === "completed" && isParticipant}
        mode="DUEL"
        isDraw={duel.is_draw}
        isWinner={!duel.is_draw && duel.winner_id === user?.id}
        opponentName={oppUser?.username ?? null}
        solvedCount={mySolved}
        problemCount={duel.problem_count}
        solveSeconds={myTime}
        ratingBefore={myBefore}
        ratingAfter={myAfter}
        isRated={duel.is_rated}
        newBadges={myBadges}
        onRematch={duel.opponent ? handleRematch : null}
        rematchBusy={busy}
        rematchError={actionErr}
        onNewGame={() => {
          setShowResultModal(false);
          navigate("/arena");
        }}
        onViewScoreboard={() => setShowResultModal(false)}
      />

      {actionErr && (
        <div className="flex items-center gap-2 rounded-xl border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-300">
          <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{actionErr}</span>
        </div>
      )}

      {duel.platform_error && (
        <div className="flex items-center gap-2 rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-xs text-amber-300">
          <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{duel.platform_error} — retrying automatically on next check.</span>
        </div>
      )}

      {/* Top header & scoreboard */}
      <Card className="border-sky-500/25 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="sky" className="uppercase">
              Duel #{duel.id} • {duel.platform}
            </Badge>
            <Badge tone="neutral">
              {duel.is_rated ? "Rated" : "Unrated"} • {duel.duration_minutes}m
            </Badge>
            {isSpectator && duel.status === "active" && <Badge tone="attempted">Spectating</Badge>}
          </div>

          <div className="flex items-center gap-2 rounded-2xl border border-sky-500/40 bg-slate-950 px-3.5 py-2 shadow-inner">
            <Clock className="h-4 w-4 text-sky-400" aria-hidden="true" />
            <span className="font-mono text-sm font-bold tabular-nums text-white">
              {duel.status === "active"
                ? `Time Left: ${formatMmSs(secondsLeft)}`
                : duel.status === "finalizing"
                ? "Finalizing results..."
                : duel.status === "ready_check"
                ? `Ready Check: ${formatMmSs(secondsLeft)}`
                : matchOverLabel}
            </span>
          </div>
        </div>

        <div className="grid grid-cols-1 items-center gap-4 md:grid-cols-3">
          {/* Challenger */}
          <div className="flex items-center gap-3 rounded-xl border border-slate-800 bg-slate-950/70 p-4">
            <Avatar user={duel.challenger} size="md" />
            <div className="min-w-0 flex-1">
              <Link to={`/u/${duel.challenger?.username}`} className="truncate font-semibold text-white hover:text-sky-400">
                @{duel.challenger?.username}
              </Link>
              <p className="text-xs text-slate-400">Elo {duel.challenger?.duel_rating}</p>
            </div>
            <div className="text-right">
              <p className="flex items-center justify-end text-lg font-bold tabular-nums text-sky-400">
                <span>
                  {duel.scoreboard.challenger_solved}/{duel.problem_count}
                </span>
                {duel.status === "active" && duel.challenger?.username && (
                  <button
                    type="button"
                    title={`Refresh @${duel.challenger.username} status`}
                    aria-label={`Refresh ${duel.challenger.username}`}
                    disabled={
                      refreshingPlayer === duel.challenger.username.toLowerCase() ||
                      (playerCooldowns[duel.challenger.username.toLowerCase()] || 0) > nowMs
                    }
                    onClick={() => refreshPlayer(duel.challenger.username)}
                    className="ml-1.5 inline-flex h-6 w-6 items-center justify-center rounded-lg text-slate-300 transition duration-150 hover:bg-slate-800 hover:text-sky-400 disabled:opacity-30"
                  >
                    <RefreshCw
                      className={`h-3.5 w-3.5 ${
                        refreshingPlayer === duel.challenger.username.toLowerCase() ? "animate-spin" : ""
                      }`}
                      aria-hidden="true"
                    />
                  </button>
                )}
              </p>
              <p className="font-mono text-xs tabular-nums text-slate-400">
                {formatMmSs(duel.scoreboard.challenger_total_seconds)}
              </p>
            </div>
          </div>

          <div className="text-center text-xs font-bold uppercase tracking-widest text-slate-500">VS</div>

          {/* Opponent */}
          <div className="flex items-center gap-3 rounded-xl border border-slate-800 bg-slate-950/70 p-4">
            {duel.opponent ? (
              <>
                <Avatar user={duel.opponent} size="md" />
                <div className="min-w-0 flex-1">
                  <Link
                    to={`/u/${duel.opponent?.username}`}
                    className="truncate font-semibold text-white hover:text-sky-400"
                  >
                    @{duel.opponent?.username}
                  </Link>
                  <p className="text-xs text-slate-400">Elo {duel.opponent?.duel_rating}</p>
                </div>
                <div className="text-right">
                  <p className="flex items-center justify-end text-lg font-bold tabular-nums text-sky-400">
                    <span>
                      {duel.scoreboard.opponent_solved}/{duel.problem_count}
                    </span>
                    {duel.status === "active" && duel.opponent?.username && (
                      <button
                        type="button"
                        title={`Refresh @${duel.opponent.username} status`}
                        aria-label={`Refresh ${duel.opponent.username}`}
                        disabled={
                          refreshingPlayer === duel.opponent.username.toLowerCase() ||
                          (playerCooldowns[duel.opponent.username.toLowerCase()] || 0) > nowMs
                        }
                        onClick={() => refreshPlayer(duel.opponent.username)}
                        className="ml-1.5 inline-flex h-6 w-6 items-center justify-center rounded-lg text-slate-300 transition duration-150 hover:bg-slate-800 hover:text-sky-400 disabled:opacity-30"
                      >
                        <RefreshCw
                          className={`h-3.5 w-3.5 ${
                            refreshingPlayer === duel.opponent.username.toLowerCase() ? "animate-spin" : ""
                          }`}
                          aria-hidden="true"
                        />
                      </button>
                    )}
                  </p>
                  <p className="font-mono text-xs tabular-nums text-slate-400">
                    {formatMmSs(duel.scoreboard.opponent_total_seconds)}
                  </p>
                </div>
              </>
            ) : (
              <div className="w-full text-center text-sm text-slate-400">Open Challenge — Waiting for opponent</div>
            )}
          </div>
        </div>
      </Card>

      {/* Pending invitation summary */}
      {duel.status === "pending" && (
        <Card className="space-y-4">
          <h2 className="text-lg font-semibold text-white">Challenge Settings Summary</h2>
          <div className="grid gap-3 rounded-xl border border-slate-800 bg-slate-950/60 p-4 text-xs text-slate-300 sm:grid-cols-3">
            <div>
              Platform: <strong className="uppercase text-white">{duel.platform}</strong>
            </div>
            <div>
              Problems: <strong className="text-white">{duel.problem_count}</strong>
            </div>
            <div>
              Duration: <strong className="text-white">{duel.duration_minutes} mins</strong>
            </div>
            {duel.cf_count > 0 && (
              <div>
                CF Rating: <strong className="text-white">{duel.cf_min_rating}–{duel.cf_max_rating}</strong>
              </div>
            )}
            {duel.cf_min_year && (
              <div>
                CF Freshness: <strong className="text-white">After {duel.cf_min_year}</strong>
              </div>
            )}
            {duel.lc_count > 0 && (
              <div>
                LC Diffs: <strong className="text-white">{duel.lc_difficulties.join(", ")}</strong>
              </div>
            )}
            <div>
              Include Tags: <strong className="text-white">{duel.include_tags.join(", ") || "Any"}</strong>
            </div>
            <div>
              Exclude Tags: <strong className="text-white">{duel.exclude_tags.join(", ") || "None"}</strong>
            </div>
            <div>
              Expires: <strong className="text-white">{formatIST(duel.invite_expires_at)}</strong>
            </div>
          </div>

          <div className="flex flex-wrap gap-3 pt-1">
            {((duel.is_open && !isChallenger) || isOpponent) && (
              <Button variant="primary" disabled={busy} onClick={() => runAction(() => api.post(`/api/duels/${duel.id}/accept`))}>
                {busy ? "Selecting Problems..." : "Accept Challenge"}
              </Button>
            )}
            {isOpponent && (
              <Button variant="dangerOutline" disabled={busy} onClick={() => runAction(() => api.post(`/api/duels/${duel.id}/reject`))}>
                Decline
              </Button>
            )}
            {isChallenger && (
              <Button variant="secondary" disabled={busy} onClick={() => runAction(() => api.post(`/api/duels/${duel.id}/cancel`))}>
                Cancel Challenge
              </Button>
            )}
          </div>
        </Card>
      )}

      {/* Ready check banner */}
      {duel.status === "ready_check" && (
        <Card variant="accent" className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-bold text-sky-300">Ready Check — Review Problems</h2>
              <p className="text-xs text-slate-300">
                Timer starts when both players click Ready. Auto-cancels in {formatMmSs(secondsLeft)} if not ready.
              </p>
            </div>
            {isParticipant && (
              <Button variant="primary" disabled={busy || myReady} onClick={() => runAction(() => api.post(`/api/duels/${duel.id}/ready`))}>
                {myReady ? (
                  <>
                    <Check className="h-4 w-4" aria-hidden="true" />
                    Ready (Waiting)
                  </>
                ) : (
                  "I'm Ready"
                )}
              </Button>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <Badge tone={duel.challenger_ready ? "solved" : "neutral"}>
              @{duel.challenger?.username}: {duel.challenger_ready ? "Ready" : "Waiting..."}
            </Badge>
            <Badge tone={duel.opponent_ready ? "solved" : "neutral"}>
              @{duel.opponent?.username}: {duel.opponent_ready ? "Ready" : "Waiting..."}
            </Badge>
            {isParticipant && duel.lc_count > 0 && (
              <span className="text-slate-300">Your LeetCode re-rolls left: {myRerollsLeft}/2</span>
            )}
          </div>
        </Card>
      )}

      {/* Spectator banner */}
      {duel.status === "completed" && isSpectator && (
        <Card variant="accent" padding="sm" className="text-center text-sm font-semibold text-sky-200">
          {duel.is_draw
            ? "The duel ended in a draw!"
            : winnerUser
            ? `@${winnerUser.username} won the duel!`
            : "Match over!"}
        </Card>
      )}

      {/* Finalizing banner */}
      {duel.status === "finalizing" && (
        <Card variant="accent" padding="sm" className="text-sm text-sky-200">
          <p className="font-semibold text-sky-300">Finalizing results...</p>
          <p className="mt-1 text-xs text-slate-300">
            Running final verification for both players. Winners are still decided by exact submission timestamps.
          </p>
        </Card>
      )}

      {/* Result summary */}
      {(duel.status === "completed" || duel.status === "cancelled" || duel.status === "expired" || duel.status === "declined") && (
        <Card className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-xl font-bold text-white">
                {duel.status === "completed"
                  ? duel.is_draw
                    ? "Match Ended in a Draw"
                    : `Winner: @${duel.winner_id === duel.challenger?.id ? duel.challenger?.username : duel.opponent?.username}`
                  : `Duel ${duel.status.toUpperCase()}`}
              </h2>
              {duel.cancel_reason && <p className="text-xs text-slate-400">{duel.cancel_reason}</p>}
              {duel.status === "completed" && duel.is_rated && duel.challenger_rating_after !== null && (
                <p className="mt-1 text-xs text-slate-300">
                  Elo changes: @{duel.challenger?.username}{" "}
                  <strong>
                    {duel.challenger_rating_before} → {duel.challenger_rating_after}
                  </strong>{" "}
                  • @{duel.opponent?.username}{" "}
                  <strong>
                    {duel.opponent_rating_before} → {duel.opponent_rating_after}
                  </strong>
                </p>
              )}
              {(duel.new_badges || []).length > 0 && (
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  <span className="text-xs font-semibold text-sky-400">New Badges:</span>
                  {Array.from(new Map(duel.new_badges.map((b) => [b.slug, b])).values()).map((b) => (
                    <Badge key={b.slug} tone="sky" title={b.description}>
                      <Award className="h-3.5 w-3.5" aria-hidden="true" />
                      {b.name}
                    </Badge>
                  ))}
                </div>
              )}
            </div>
            {isParticipant && duel.opponent && (
              <Button variant="primary" size="sm" disabled={busy} onClick={handleRematch}>
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                Rematch (Same Settings)
              </Button>
            )}
          </div>
        </Card>
      )}

      {/* Problems table */}
      {duel.problems.length > 0 && (
        <Card className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-lg font-semibold text-white">Duel Problems</h2>
            {duel.lc_count > 0 && (
              <span className="text-xs text-amber-300">
                Unsolved check is partial on LeetCode; use Re-roll if you already solved it.
              </span>
            )}
          </div>

          <div className="overflow-x-auto rounded-xl border border-slate-800">
            <table className="w-full text-left text-sm">
              <thead className="sticky top-0 z-10 border-b border-slate-800 bg-slate-950 text-xs uppercase text-slate-400">
                <tr>
                  <th className="px-3 py-2.5">Problem</th>
                  <th className="px-3 py-2.5">Platform</th>
                  <th className="px-3 py-2.5">Difficulty</th>
                  <th className="px-3 py-2.5">@{duel.challenger?.username}</th>
                  <th className="px-3 py-2.5">@{duel.opponent?.username}</th>
                  {duel.status === "ready_check" && duel.lc_count > 0 && <th className="px-3 py-2.5">Action</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {duel.problems.map((p) => (
                  <tr key={p.id} className="even:bg-slate-950/40">
                    <td className="px-3 py-3">
                      <a
                        href={p.url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1.5 font-medium text-sky-400 hover:underline"
                      >
                        <span>{p.title}</span>
                        <ExternalLink className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                      </a>
                    </td>
                    <td className="px-3 py-3 text-xs uppercase text-slate-300">{p.platform}</td>
                    <td className="px-3 py-3 text-xs text-slate-300">{p.difficulty_label}</td>
                    <td className="px-3 py-3 text-xs">
                      {p.challenger_status === "solved" ? (
                        <Badge tone="solved" className="font-mono tabular-nums">
                          Solved ({formatMmSs(p.challenger_solve_seconds)})
                        </Badge>
                      ) : p.challenger_status === "attempted" ? (
                        <Badge tone="attempted">Attempted</Badge>
                      ) : (
                        <span className="text-slate-500">Not tried</span>
                      )}
                    </td>
                    <td className="px-3 py-3 text-xs">
                      {p.opponent_status === "solved" ? (
                        <Badge tone="solved" className="font-mono tabular-nums">
                          Solved ({formatMmSs(p.opponent_solve_seconds)})
                        </Badge>
                      ) : p.opponent_status === "attempted" ? (
                        <Badge tone="attempted">Attempted</Badge>
                      ) : (
                        <span className="text-slate-500">Not tried</span>
                      )}
                    </td>
                    {duel.status === "ready_check" && duel.lc_count > 0 && (
                      <td className="px-3 py-3">
                        {p.platform === "leetcode" && isParticipant && myRerollsLeft > 0 && (
                          <Button
                            variant="soft"
                            size="xs"
                            disabled={busy}
                            onClick={() => runAction(() => api.post(`/api/duels/${duel.id}/reroll`, { duel_problem_id: p.id }))}
                          >
                            <RotateCcw className="h-3 w-3" aria-hidden="true" />
                            Re-roll
                          </Button>
                        )}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {duel.status === "active" && (
            <div className="flex flex-wrap items-center justify-between gap-3 pt-1 text-xs text-slate-400">
              <span>
                Started: {formatIST(duel.start_time)} • Ends: {formatIST(duel.end_time)}
              </span>
              {isParticipant && (
                <Button
                  variant="dangerOutline"
                  size="sm"
                  disabled={busy}
                  onClick={() => {
                    if (window.confirm("Give up this duel? Your opponent will win immediately.")) {
                      runAction(() => api.post(`/api/duels/${duel.id}/give-up`));
                    }
                  }}
                >
                  <Flag className="h-3.5 w-3.5" aria-hidden="true" />
                  Give Up
                </Button>
              )}
            </div>
          )}
        </Card>
      )}
    </div>
  );
}
