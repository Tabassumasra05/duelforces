// Temporary placeholder view for pages built in upcoming phases.

import { useParams } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

export default function PlaceholderPage({ title, subtitle }) {
  const { user } = useAuth();
  const { username } = useParams();

  return (
    <div className="mx-auto max-w-4xl px-4 py-12">
      <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-8">
        <span className="rounded bg-sky-500/15 px-2.5 py-1 text-xs font-semibold text-sky-400">
          Coming in Next Phase
        </span>
        <h1 className="mt-3 text-2xl font-bold text-white">
          {title} {username ? `(@${username})` : ""}
        </h1>
        <p className="mt-2 text-sm text-slate-400">{subtitle}</p>
        <p className="mt-4 text-xs text-slate-500">Logged in as @{user?.username}</p>
      </div>
    </div>
  );
}
