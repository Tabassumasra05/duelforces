// Full-screen post-match popup showing Victory/Defeat/Draw, Battle podium, Elo delta, badges, and actions.

import { Award, Handshake, Medal, RotateCcw, Swords, Trophy } from "lucide-react";
import Badge from "./ui/Badge";
import Button from "./ui/Button";

function formatMmSs(totalSeconds) {
  if (totalSeconds === null || totalSeconds === undefined) return "—";
  const s = Math.max(0, Math.floor(totalSeconds));
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return `${String(m).padStart(2, "0")}:${String(rem).padStart(2, "0")}`;
}

function formatOrdinalPlace(rank) {
  if (rank === 1) return "1st";
  if (rank === 2) return "2nd";
  if (rank === 3) return "3rd";
  const mod100 = rank % 100;
  if (mod100 >= 11 && mod100 <= 13) return `${rank}th`;
  const mod10 = rank % 10;
  if (mod10 === 1) return `${rank}st`;
  if (mod10 === 2) return `${rank}nd`;
  if (mod10 === 3) return `${rank}rd`;
  return `${rank}th`;
}

const CONFETTI_PIECES = [
  { left: "6%", delay: "0s", color: "bg-sky-400" },
  { left: "12%", delay: "0.18s", color: "bg-amber-400" },
  { left: "18%", delay: "0.08s", color: "bg-emerald-400" },
  { left: "24%", delay: "0.28s", color: "bg-sky-300" },
  { left: "31%", delay: "0.12s", color: "bg-purple-400" },
  { left: "38%", delay: "0.35s", color: "bg-amber-300" },
  { left: "45%", delay: "0.05s", color: "bg-emerald-300" },
  { left: "52%", delay: "0.22s", color: "bg-sky-400" },
  { left: "59%", delay: "0.15s", color: "bg-rose-400" },
  { left: "66%", delay: "0.3s", color: "bg-amber-400" },
  { left: "73%", delay: "0.1s", color: "bg-emerald-400" },
  { left: "80%", delay: "0.25s", color: "bg-sky-300" },
  { left: "87%", delay: "0.06s", color: "bg-purple-400" },
  { left: "93%", delay: "0.2s", color: "bg-amber-300" },
];

export default function MatchOverModal({
  open,
  mode = "DUEL",
  isDraw = false,
  isWinner = false,
  myRank = null,
  totalPlayers = 2,
  opponentName = null,
  solvedCount = 0,
  problemCount = 1,
  solveSeconds = 0,
  ratingBefore = null,
  ratingAfter = null,
  isRated = true,
  newBadges = [],
  podium = [],
  onRematch = null,
  rematchBusy = false,
  rematchError = "",
  onNewGame,
  onViewScoreboard,
}) {
  if (!open) return null;

  const isBattle = mode === "BATTLE";
  const showVictoryConfetti = isWinner && !isDraw;
  const ratingDelta = ratingBefore !== null && ratingAfter !== null ? ratingAfter - ratingBefore : null;

  const uniqueBadges = [];
  const seenSlugs = new Set();
  for (const b of newBadges || []) {
    if (!seenSlugs.has(b.slug)) {
      seenSlugs.add(b.slug);
      uniqueBadges.push(b);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/85 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label="Match Over"
    >
      <div className="relative max-h-[90vh] w-full max-w-lg overflow-y-auto overflow-x-hidden rounded-2xl border border-slate-700/80 bg-slate-900 p-6 shadow-2xl">
        {/* Lightweight CSS confetti on Victory */}
        {showVictoryConfetti && (
          <div className="pointer-events-none absolute inset-x-0 top-0 h-44 overflow-hidden" aria-hidden="true">
            {CONFETTI_PIECES.map((c, idx) => (
              <span
                key={idx}
                style={{ left: c.left, animationDelay: c.delay }}
                className={`df-confetti-piece absolute top-0 h-2.5 w-1.5 rounded-sm ${c.color}`}
              />
            ))}
          </div>
        )}

        <div className="relative text-center">
          <p className="text-xs font-semibold uppercase tracking-widest text-sky-400">Match Over</p>

          {isDraw ? (
            <>
              <div className="mx-auto mt-3 flex h-12 w-12 items-center justify-center rounded-2xl border border-sky-500/35 bg-sky-500/15 text-sky-300">
                <Handshake className="h-6 w-6" aria-hidden="true" />
              </div>
              <h2 className="mt-2 text-3xl font-extrabold text-white">Draw</h2>
              <p className="mt-1 text-sm text-slate-300">Evenly matched to the wire.</p>
            </>
          ) : isWinner ? (
            <>
              <div className="mx-auto mt-3 flex h-12 w-12 items-center justify-center rounded-2xl border border-amber-400/40 bg-amber-500/15 text-amber-300">
                <Trophy className="h-6 w-6" aria-hidden="true" />
              </div>
              <h2 className="mt-2 text-3xl font-extrabold text-amber-300 sm:text-4xl">Victory!</h2>
              <p className="mt-1 text-sm text-slate-300">
                {isBattle ? "You took 1st place in the Battle Room!" : "You outsolved the competition."}
              </p>
            </>
          ) : (
            <>
              <div className="mx-auto mt-3 flex h-12 w-12 items-center justify-center rounded-2xl border border-slate-700 bg-slate-800 text-slate-300">
                <Swords className="h-6 w-6" aria-hidden="true" />
              </div>
              <h2 className="mt-2 text-3xl font-extrabold text-slate-100">Defeat</h2>
              <p className="mt-1 text-sm text-slate-400">Good fight! Better luck next time.</p>
            </>
          )}

          {isBattle && myRank !== null && (
            <div className="mt-3">
              <Badge tone={myRank === 1 ? "gold" : "sky"} className="px-3.5 py-1 text-sm">
                <Medal className="h-4 w-4" aria-hidden="true" />
                {myRank <= 3 ? formatOrdinalPlace(myRank) : `${formatOrdinalPlace(myRank)} of ${totalPlayers}`}
              </Badge>
            </div>
          )}
        </div>

        {/* Key match stats */}
        <div className="mt-5 grid grid-cols-2 gap-3 text-sm">
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5">
            <p className="text-[11px] uppercase tracking-wider text-slate-400">
              {isBattle ? "Lobby Size" : "Opponent"}
            </p>
            <p className="mt-0.5 truncate font-semibold text-white">
              {isBattle ? `${totalPlayers} Players` : opponentName ? `@${opponentName}` : "—"}
            </p>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5">
            <p className="text-[11px] uppercase tracking-wider text-slate-400">Problems Solved</p>
            <p className="mt-0.5 font-semibold text-sky-400">
              {solvedCount} / {problemCount}
            </p>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5">
            <p className="text-[11px] uppercase tracking-wider text-slate-400">Solve Time</p>
            <p className="mt-0.5 font-mono font-semibold text-white">{formatMmSs(solveSeconds)}</p>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5">
            <p className="text-[11px] uppercase tracking-wider text-slate-400">Rating Change</p>
            {isRated && ratingBefore !== null && ratingAfter !== null ? (
              <p className="mt-0.5 font-semibold text-white">
                {ratingBefore} → {ratingAfter}{" "}
                {ratingDelta !== null && (
                  <span className={ratingDelta >= 0 ? "text-emerald-400" : "text-red-400"}>
                    ({ratingDelta >= 0 ? "+" : ""}
                    {ratingDelta})
                  </span>
                )}
              </p>
            ) : (
              <p className="mt-0.5 text-slate-400">Unrated</p>
            )}
          </div>
        </div>

        {/* Small Battle Room Podium */}
        {isBattle && podium.length > 0 && (
          <div className="mt-4 rounded-xl border border-slate-800 bg-slate-950/70 p-3.5">
            <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">Podium</p>
            <div className="grid gap-2 sm:grid-cols-3">
              {podium.slice(0, 3).map((p, idx) => (
                <div
                  key={p.username}
                  className={`rounded-xl border p-2.5 text-center text-xs ${
                    idx === 0
                      ? "border-amber-400/40 bg-amber-500/10"
                      : idx === 1
                      ? "border-slate-500/40 bg-slate-800/50"
                      : "border-orange-500/40 bg-orange-500/10"
                  }`}
                >
                  <p className="font-bold text-slate-200">{formatOrdinalPlace(p.rank)}</p>
                  <p className="truncate font-semibold text-white">@{p.username}</p>
                  <p className="text-[11px] text-sky-400">
                    {p.solved}/{problemCount} • {formatMmSs(p.solveSeconds)}
                  </p>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* New badges unlocked */}
        {uniqueBadges.length > 0 && (
          <div className="mt-4 rounded-xl border border-sky-500/30 bg-sky-500/10 p-3.5">
            <p className="text-xs font-semibold text-sky-300">New Badges Earned</p>
            <div className="mt-2 flex flex-wrap gap-2">
              {uniqueBadges.map((b) => (
                <Badge key={b.slug} tone="sky" title={b.description}>
                  <Award className="h-3.5 w-3.5" aria-hidden="true" />
                  {b.name}
                </Badge>
              ))}
            </div>
          </div>
        )}

        {rematchError && (
          <div className="mt-3 rounded-xl border border-red-500/40 bg-red-500/10 px-3.5 py-2 text-xs text-red-300">
            {rematchError}
          </div>
        )}

        {/* Modal actions */}
        <div className="mt-6 flex flex-wrap justify-end gap-2.5">
          {!isBattle && onRematch && (
            <Button variant="primary" disabled={rematchBusy} onClick={onRematch}>
              <RotateCcw className="h-4 w-4" aria-hidden="true" />
              {rematchBusy ? "Sending Rematch..." : "Rematch"}
            </Button>
          )}
          <Button variant="secondary" onClick={onNewGame}>
            New Game
          </Button>
          <Button variant="soft" onClick={onViewScoreboard}>
            View Scoreboard
          </Button>
        </div>
      </div>
    </div>
  );
}
