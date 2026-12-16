// Public landing page: DuelForces branding, tagline, 3-step duel overview, and Sign Up / Login CTAs.

import { Link } from "react-router-dom";
import Logo from "../components/Logo";
import { useAuth } from "../context/AuthContext";

const GAME_MODES = [
  {
    icon: "⚡",
    title: "Quick Match",
    desc: "Instant ranked 1v1 against someone near your rating",
  },
  {
    icon: "⚔️",
    title: "Duel Room",
    desc: "Challenge a friend with a 6-character room code",
  },
  {
    icon: "👥",
    title: "Battle Room",
    desc: "3–10 players, same problems, one winner",
  },
];

const STEPS = [
  {
    num: "01",
    title: "Create your account & link handles",
    desc: "Sign up in seconds and verify your Codeforces & LeetCode handles to pull your solved history and ratings.",
  },
  {
    num: "02",
    title: "Pick a mode: Quick Match, Duel, or Battle",
    desc: "Queue into ranked 1v1 matchmaking, share a 6-character Duel Room code, or host a 3-10 player Battle Room.",
  },
  {
    num: "03",
    title: "Solve fastest & climb the Elo ladder",
    desc: "Problems are filtered so nobody has solved them before. Timestamps decide winners, Elo updates, and badges unlock.",
  },
];

export default function LandingPage() {
  const { user } = useAuth();

  return (
    <div className="mx-auto max-w-6xl px-4 py-12 md:py-20">
      {/* Hero */}
      <div className="grid items-center gap-10 md:grid-cols-2">
        <div>
          <div className="mb-4 inline-flex items-center gap-2 rounded-full border border-sky-500/30 bg-sky-500/10 px-3 py-1 text-xs font-medium text-sky-300">
            Codeforces • LeetCode • Mix Duels
          </div>
          <div className="mb-4">
            <Logo size={46} />
          </div>
          <h1 className="text-3xl font-extrabold tracking-tight text-white sm:text-5xl">
            1v1 coding duels on <span className="text-sky-400">Codeforces &amp; LeetCode</span> problems
          </h1>
          <p className="mt-4 max-w-xl text-base text-slate-300">
            Compare Codeforces &amp; LeetCode stats, battle friends in private Duel Rooms, compete in multi-player Battle
            Rooms, or queue for ranked Quick Match on common unsolved problems.
          </p>
          <div className="mt-7 flex flex-wrap gap-3">
            {user ? (
              <>
                <Link
                  to="/arena"
                  className="rounded-lg bg-sky-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-sky-400"
                >
                  Enter Arena
                </Link>
                <Link
                  to={`/u/${user.username}`}
                  className="rounded-lg border border-slate-700 px-5 py-2.5 text-sm font-semibold text-slate-200 hover:border-slate-500"
                >
                  My Profile
                </Link>
              </>
            ) : (
              <>
                <Link
                  to="/signup"
                  className="rounded-lg bg-sky-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-sky-400"
                >
                  Sign Up Free
                </Link>
                <Link
                  to="/login"
                  className="rounded-lg border border-slate-700 px-5 py-2.5 text-sm font-semibold text-slate-200 hover:border-slate-500"
                >
                  Login
                </Link>
              </>
            )}
          </div>
        </div>

        {/* Three stacked game mode cards linking to Arena when logged in, or Signup when logged out */}
        <div className="space-y-3.5">
          {GAME_MODES.map((mode) => (
            <Link
              key={mode.title}
              to={user ? "/arena" : "/signup"}
              className="group flex items-start justify-between gap-4 rounded-2xl border border-slate-800 bg-slate-900/75 p-4 shadow-lg transition duration-200 hover:-translate-y-0.5 hover:border-sky-500/60 hover:bg-slate-900 hover:shadow-[0_0_24px_-4px_rgba(56,189,248,0.3)] sm:p-5"
            >
              <div className="flex items-start gap-3.5 sm:gap-4">
                <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-sky-500/25 bg-sky-500/10 text-xl transition group-hover:border-sky-400/50 group-hover:bg-sky-500/20">
                  <span aria-hidden="true">{mode.icon}</span>
                </div>
                <div>
                  <h2 className="text-base font-bold text-white transition group-hover:text-sky-300 sm:text-lg">
                    {mode.title}
                  </h2>
                  <p className="mt-1 text-sm leading-snug text-slate-300">{mode.desc}</p>
                </div>
              </div>
              <span className="mt-1 shrink-0 text-sm font-semibold text-slate-500 transition group-hover:translate-x-0.5 group-hover:text-sky-400">
                →
              </span>
            </Link>
          ))}
        </div>
      </div>

      {/* How duels work */}
      <section className="mt-16">
        <h2 className="text-2xl font-bold text-white">How DuelForces works</h2>
        <p className="mt-1 text-sm text-slate-400">Three simple steps from signup to your first coding battle.</p>
        <div className="mt-6 grid gap-5 md:grid-cols-3">
          {STEPS.map((step) => (
            <div key={step.num} className="rounded-xl border border-slate-800 bg-slate-900/60 p-6">
              <span className="inline-block rounded-md bg-sky-500/15 px-2.5 py-1 text-xs font-bold text-sky-400">
                STEP {step.num}
              </span>
              <h3 className="mt-3 text-lg font-semibold text-white">{step.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-slate-400">{step.desc}</p>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
