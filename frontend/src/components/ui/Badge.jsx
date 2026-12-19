// Consistent status, platform, and mode pill Badge used across cards, tables, and match headers.

const TONES = {
  sky: "border-sky-500/40 bg-sky-500/15 text-sky-300",
  solved: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
  attempted: "border-amber-500/40 bg-amber-500/15 text-amber-300",
  neutral: "border-slate-700 bg-slate-800/80 text-slate-300",
  danger: "border-red-500/40 bg-red-500/15 text-red-300",
  gold: "border-amber-400/50 bg-amber-500/15 text-amber-200",
};

export default function Badge({ tone = "neutral", className = "", children, ...props }) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-0.5 text-xs font-semibold ${
        TONES[tone] || TONES.neutral
      } ${className}`}
      {...props}
    >
      {children}
    </span>
  );
}
