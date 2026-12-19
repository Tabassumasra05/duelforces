// Public landing page: branding, 2x2 grid of all 4 game modes, 3-step overview, and Sign Up / Login CTAs.

import { Link } from "react-router-dom";
import { ArrowRight, Swords, Target, Users, Zap } from "lucide-react";
import Logo from "../components/Logo";
import Badge from "../components/ui/Badge";
import { buttonClass } from "../components/ui/Button";
import Card from "../components/ui/Card";
import { useAuth } from "../context/AuthContext";

const GAME_MODES = [
  {
    icon: Zap,
    tag: "Ranked 1v1",
    title: "Quick Match",
    desc: "Instant ranked 1v1 against someone near your rating",
  },
  {
    icon: Swords,
    tag: "6-Char Code",
    title: "Duel Room",
    desc: "Challenge a friend with a 6-character room code",
  },
  {
    icon: Users,
    tag: "3–10 Players",
    title: "Battle Room",
    desc: "3–10 players, same problems, one winner",
  },
  {
    icon: Target,
    tag: "Smart Defaults",
    title: "Solo Practice",
    desc: "Practice alone with smart, profile-based settings",
  },
];

const STEPS = [
  {
    num: "01",
    title: "Create your account & link handles",
    desc: "Sign up in seconds and verify your Codeforces & LeetCode handles to sync your solved history and ratings.",
  },
  {
    num: "02",
    title: "Pick Quick Match, Duel Room, Battle Room, or Solo Practice",
    desc: "Queue into ranked 1v1, share a 6-char Duel code, host a 3–10 player Battle, or train solo on weak topics.",
  },
  {
    num: "03",
    title: "Solve fastest, track personal bests & climb",
    desc: "Unseen problems keep every round fair. Timestamps decide winners, Elo updates, and badges unlock.",
  },
];

export default function LandingPage() {
  const { user } = useAuth();

  return (
    <div className="mx-auto max-w-6xl px-4 py-12 md:py-20">
      {/* Hero */}
      <div className="grid items-center gap-10 lg:grid-cols-12">
        <div className="lg:col-span-5">
          <Badge tone="sky" className="mb-4 rounded-full px-3 py-1">
            Codeforces • LeetCode • Mix Modes
          </Badge>
          <div className="mb-4">
            <Logo size={46} />
          </div>
          <h1 className="text-3xl font-extrabold tracking-tight text-white sm:text-5xl">
            1v1 coding duels on <span className="text-sky-400">Codeforces &amp; LeetCode</span> problems
          </h1>
          <p className="mt-4 max-w-xl text-base leading-relaxed text-slate-300">
            Compare Codeforces &amp; LeetCode stats, battle friends in private Duel Rooms, compete in multi-player Battle
            Rooms, queue for ranked Quick Match, or sharpen skills in Solo Practice.
          </p>
          <div className="mt-7 flex flex-wrap gap-3">
            {user ? (
              <>
                <Link to="/arena" className={buttonClass("primary", "lg")}>
                  Enter Arena
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Link>
                <Link to={`/u/${user.username}`} className={buttonClass("secondary", "lg")}>
                  My Profile
                </Link>
              </>
            ) : (
              <>
                <Link to="/signup" className={buttonClass("primary", "lg")}>
                  Sign Up Free
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Link>
                <Link to="/login" className={buttonClass("secondary", "lg")}>
                  Login
                </Link>
              </>
            )}
          </div>
        </div>

        {/* Four game mode cards: 2x2 grid on desktop/tablet, stacked on mobile */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:col-span-7">
          {GAME_MODES.map((mode) => {
            const Icon = mode.icon;
            return (
              <Link key={mode.title} to={user ? "/arena" : "/signup"} className="group block h-full">
                <Card hover padding="md" className="flex h-full flex-col justify-between gap-4">
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-sky-500/30 bg-sky-500/10 text-sky-400 transition duration-150 group-hover:border-sky-400/60 group-hover:bg-sky-500/20">
                      <Icon className="h-5 w-5" aria-hidden="true" />
                    </div>
                    <Badge tone="neutral">{mode.tag}</Badge>
                  </div>
                  <div>
                    <h2 className="flex items-center justify-between text-base font-bold text-white transition duration-150 group-hover:text-sky-300 sm:text-lg">
                      <span>{mode.title}</span>
                      <ArrowRight
                        className="h-4 w-4 text-slate-500 transition duration-150 group-hover:translate-x-0.5 group-hover:text-sky-400"
                        aria-hidden="true"
                      />
                    </h2>
                    <p className="mt-1.5 text-sm leading-relaxed text-slate-300">{mode.desc}</p>
                  </div>
                </Card>
              </Link>
            );
          })}
        </div>
      </div>

      {/* How duels work */}
      <section className="mt-16 sm:mt-20">
        <h2 className="text-2xl font-bold tracking-tight text-white">How DuelForces works</h2>
        <p className="mt-1 text-sm text-slate-400">Three simple steps from signup to your first coding battle or solo session.</p>
        <div className="mt-6 grid gap-5 md:grid-cols-3">
          {STEPS.map((step) => (
            <Card key={step.num} padding="md">
              <Badge tone="sky">STEP {step.num}</Badge>
              <h3 className="mt-3 text-lg font-semibold leading-snug text-white">{step.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-slate-400">{step.desc}</p>
            </Card>
          ))}
        </div>
      </section>
    </div>
  );
}
