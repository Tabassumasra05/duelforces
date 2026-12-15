// Public landing page: DuelForces branding, tagline, 3-step duel overview, and Sign Up / Login CTAs.

import { Link } from "react-router-dom";
import Logo from "../components/Logo";
import { useAuth } from "../context/AuthContext";

const STEPS = [
  {
    num: "01",
    title: "Verify your @iiita.ac.in account",
    desc: "Sign up with your IIIT Allahabad email, confirm with a 6-digit OTP, and link your Codeforces & LeetCode profiles.",
  },
  {
    num: "02",
    title: "Challenge a batchmate or post open",
    desc: "Pick 1, 3, or 5 problems by rating, difficulty, and tags. Problems are picked only from problems neither player has solved.",
  },
  {
    num: "03",
    title: "Race the clock & climb the Elo",
    desc: "Solve fastest with accurate submission timestamps. Earn duel Elo, track streaks, and collect campus badges.",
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
            Exclusively for IIIT Allahabad (@iiita.ac.in)
          </div>
          <div className="mb-4">
            <Logo size={46} />
          </div>
          <h1 className="text-3xl font-extrabold tracking-tight text-white sm:text-5xl">
            1v1 coding duels for <span className="text-sky-400">IIIT Allahabad</span>
          </h1>
          <p className="mt-4 max-w-xl text-base text-slate-300">
            Compare Codeforces & LeetCode stats with batchmates, challenge friends to live head-to-head battles on
            unsolved problems, and climb the campus Elo leaderboard.
          </p>
          <div className="mt-7 flex flex-wrap gap-3">
            {user ? (
              <>
                <Link
                  to="/arena"
                  className="rounded-lg bg-sky-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-sky-400"
                >
                  Enter Duel Arena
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
                  Sign Up with IIITA Email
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

        {/* Custom vector illustration placeholder representing a live 1v1 duel */}
        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 shadow-xl">
          <div className="mb-4 flex items-center justify-between border-b border-slate-800 pb-3">
            <span className="text-xs font-semibold uppercase tracking-wider text-sky-400">Live Duel Preview</span>
            <span className="rounded bg-slate-800 px-2 py-0.5 text-xs text-slate-300">30:00 IST</span>
          </div>
          <div className="grid grid-cols-3 items-center gap-3 text-center">
            <div className="rounded-xl border border-slate-800 bg-slate-950 p-4">
              <div className="mx-auto mb-2 flex h-10 w-10 items-center justify-center rounded-full bg-sky-500/20 text-sm font-bold text-sky-300">
                P1
              </div>
              <p className="text-sm font-semibold text-white">iit2025063</p>
              <p className="text-xs text-slate-400">Elo 1248</p>
              <p className="mt-2 text-lg font-bold text-sky-400">2 / 3 AC</p>
            </div>
            <div className="flex flex-col items-center">
              <Logo size={42} showText={false} />
              <span className="mt-2 text-xs font-semibold uppercase tracking-widest text-slate-400">VS</span>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950 p-4">
              <div className="mx-auto mb-2 flex h-10 w-10 items-center justify-center rounded-full bg-slate-800 text-sm font-bold text-slate-200">
                P2
              </div>
              <p className="text-sm font-semibold text-white">iec2025019</p>
              <p className="text-xs text-slate-400">Elo 1215</p>
              <p className="mt-2 text-lg font-bold text-slate-300">1 / 3 AC</p>
            </div>
          </div>
          <div className="mt-4 space-y-2 text-xs text-slate-400">
            <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-2">
              <span>Problem A • Rating 1200</span>
              <span className="text-sky-400">Solved 06m 12s</span>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-2">
              <span>Problem B • Rating 1400</span>
              <span className="text-sky-400">Solved 14m 40s</span>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-2">
              <span>Problem C • Rating 1600</span>
              <span className="text-slate-500">In progress...</span>
            </div>
          </div>
        </div>
      </div>

      {/* How duels work */}
      <section className="mt-16">
        <h2 className="text-2xl font-bold text-white">How duels work</h2>
        <p className="mt-1 text-sm text-slate-400">Three simple steps from signup to your first 1v1 coding battle.</p>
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
