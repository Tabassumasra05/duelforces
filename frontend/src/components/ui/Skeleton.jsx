// Shimmering skeleton placeholders and subtle post-5s slow indicator (no backend/hosting jargon).

import Logo from "../Logo";
import { useAuth } from "../../context/AuthContext";

export function Skeleton({ className = "h-4 w-full" }) {
  return <div aria-hidden="true" className={`df-skeleton rounded-xl ${className}`} />;
}

export function SlowWaitingNote() {
  const { slowRequest } = useAuth();
  if (!slowRequest) return null;

  return (
    <div className="flex flex-col items-center gap-2 pb-2 text-center" role="status" aria-live="polite">
      <Logo size={32} showText={false} />
      <p className="text-xs text-slate-400">Almost there...</p>
    </div>
  );
}

export function CardsSkeleton({ count = 4, cols = "sm:grid-cols-2 lg:grid-cols-4" }) {
  return (
    <div className="space-y-6">
      <SlowWaitingNote />
      <div className={`grid gap-4 ${cols}`}>
        {Array.from({ length: count }).map((_, idx) => (
          <div key={idx} className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-4">
            <div className="flex items-center justify-between">
              <Skeleton className="h-4 w-24" />
              <Skeleton className="h-5 w-16" />
            </div>
            <Skeleton className="h-6 w-3/4" />
            <Skeleton className="h-10 w-full" />
            <Skeleton className="h-9 w-full" />
          </div>
        ))}
      </div>
    </div>
  );
}

export function TableSkeleton({ rows = 6 }) {
  return (
    <div className="space-y-4">
      <SlowWaitingNote />
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-3">
        <Skeleton className="h-8 w-full" />
        {Array.from({ length: rows }).map((_, idx) => (
          <Skeleton key={idx} className="h-11 w-full" />
        ))}
      </div>
    </div>
  );
}

export function ProfileSkeleton() {
  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      <SlowWaitingNote />
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 flex items-center gap-4">
        <Skeleton className="h-16 w-16 rounded-full" />
        <div className="flex-1 space-y-2.5">
          <Skeleton className="h-6 w-48" />
          <Skeleton className="h-4 w-72" />
        </div>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <Skeleton className="h-44 w-full rounded-2xl" />
        <Skeleton className="h-44 w-full rounded-2xl" />
      </div>
      <Skeleton className="h-64 w-full rounded-2xl" />
    </div>
  );
}
