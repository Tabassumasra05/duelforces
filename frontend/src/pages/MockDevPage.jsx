// Dev-only mock simulator UI (only works when backend MOCK_MODE=true).

import { useEffect, useState } from "react";
import { api } from "../api/client";

export default function MockDevPage() {
  const [state, setState] = useState({ duels: [], recent_events: [] });
  const [platform, setPlatform] = useState("codeforces");
  const [handle, setHandle] = useState("");
  const [problemKey, setProblemKey] = useState("");
  const [verdict, setVerdict] = useState("OK");

  const [bioUser, setBioUser] = useState("");
  const [bioToken, setBioToken] = useState("");

  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const loadState = async () => {
    try {
      const res = await api.get("/api/dev/mock/state");
      setState(res);
      setErr("");
    } catch (e) {
      setErr(e.message || "Mock mode is disabled.");
    }
  };

  useEffect(() => {
    loadState();
  }, []);

  const simulateSolve = async (e) => {
    e.preventDefault();
    setMsg("");
    setErr("");
    try {
      const res = await api.post("/api/dev/mock/simulate-submission", {
        platform,
        handle,
        problem_key: problemKey,
        verdict,
      });
      setMsg(res.message);
      await loadState();
    } catch (e2) {
      setErr(e2.message);
    }
  };

  const quickSolve = async (plat, h, pKey) => {
    setMsg("");
    setErr("");
    try {
      const res = await api.post("/api/dev/mock/simulate-submission", {
        platform: plat,
        handle: h,
        problem_key: pKey,
        verdict: "OK",
      });
      setMsg(res.message);
      await loadState();
    } catch (e2) {
      setErr(e2.message);
    }
  };

  const simulateBio = async (e) => {
    e.preventDefault();
    setMsg("");
    setErr("");
    try {
      const res = await api.post("/api/dev/mock/simulate-lc-bio", {
        username: bioUser,
        token: bioToken,
      });
      setMsg(res.message);
      await loadState();
    } catch (e2) {
      setErr(e2.message);
    }
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6 px-4 py-8">
      <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-4">
        <h1 className="text-xl font-bold text-amber-300">DEV ONLY — Mock Submission Simulator</h1>
        <p className="text-xs text-amber-200/80">
          Available only when MOCK_MODE=true. Simulate Codeforces/LeetCode submissions and bio tokens locally.
        </p>
      </div>

      {msg && <div className="rounded-lg border border-sky-500/40 bg-sky-500/10 px-4 py-2 text-sm text-sky-300">{msg}</div>}
      {err && <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-2 text-sm text-red-300">{err}</div>}

      {/* One-click buttons for active duels */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
        <h2 className="text-lg font-semibold text-white">Active / Ready Check Duels ({state.duels.length})</h2>
        {state.duels.length === 0 ? (
          <p className="text-xs text-slate-400">No active or ready_check duels right now.</p>
        ) : (
          <div className="space-y-4">
            {state.duels.map((d) => (
              <div key={d.id} className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 space-y-2">
                <div className="text-sm font-semibold text-white">
                  Duel #{d.id} ({d.status}) • @{d.challenger.username} vs @{d.opponent?.username}
                </div>
                <div className="space-y-2">
                  {d.problems.map((p) => {
                    const cHandle = p.platform === "codeforces" ? d.challenger.cf_handle : d.challenger.lc_username;
                    const oHandle = p.platform === "codeforces" ? d.opponent?.cf_handle : d.opponent?.lc_username;
                    return (
                      <div key={p.id} className="flex flex-wrap items-center justify-between gap-2 rounded bg-slate-900 px-3 py-2 text-xs">
                        <span>
                          [{p.platform}] {p.title} ({p.problem_key})
                        </span>
                        <div className="flex gap-2">
                          {cHandle && (
                            <button
                              onClick={() => quickSolve(p.platform, cHandle, p.problem_key)}
                              className="rounded bg-sky-500 px-2.5 py-1 font-semibold text-slate-950"
                            >
                              Solve for @{d.challenger.username}
                            </button>
                          )}
                          {oHandle && (
                            <button
                              onClick={() => quickSolve(p.platform, oHandle, p.problem_key)}
                              className="rounded bg-emerald-500 px-2.5 py-1 font-semibold text-slate-950"
                            >
                              Solve for @{d.opponent.username}
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      <div className="grid gap-5 md:grid-cols-2">
        <form onSubmit={simulateSolve} className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
          <h2 className="text-base font-semibold text-white">Custom Submission (OK / COMPILATION_ERROR)</h2>
          <select
            value={platform}
            onChange={(e) => setPlatform(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          >
            <option value="codeforces">Codeforces</option>
            <option value="leetcode">LeetCode</option>
          </select>
          <input
            required
            value={handle}
            onChange={(e) => setHandle(e.target.value)}
            placeholder="CF handle or LC username"
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          />
          <input
            required
            value={problemKey}
            onChange={(e) => setProblemKey(e.target.value)}
            placeholder="Problem key (e.g. 1990:B or two-sum)"
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          />
          <select
            value={verdict}
            onChange={(e) => setVerdict(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          >
            <option value="OK">OK (Accepted)</option>
            <option value="COMPILATION_ERROR">COMPILATION_ERROR (for CF verify)</option>
          </select>
          <button type="submit" className="w-full rounded-lg bg-sky-500 py-2 text-xs font-semibold text-slate-950">
            Simulate Submission Now
          </button>
        </form>

        <form onSubmit={simulateBio} className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
          <h2 className="text-base font-semibold text-white">Simulate LeetCode Bio Token</h2>
          <input
            required
            value={bioUser}
            onChange={(e) => setBioUser(e.target.value)}
            placeholder="LeetCode username"
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          />
          <input
            required
            value={bioToken}
            onChange={(e) => setBioToken(e.target.value)}
            placeholder="Verification token (e.g. duelforces-abcd1234)"
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          />
          <button type="submit" className="w-full rounded-lg bg-sky-500 py-2 text-xs font-semibold text-slate-950">
            Inject Token into Mock LC Bio
          </button>
        </form>
      </div>
    </div>
  );
}
