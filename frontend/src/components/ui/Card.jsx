// Shared Card container with consistent border radius, subtle shadow, and optional hover lift/glow.

const PADDING_MAP = {
  none: "",
  sm: "p-4",
  md: "p-5 sm:p-6",
  lg: "p-6 sm:p-7",
};

const VARIANT_MAP = {
  default: "border-slate-800 bg-slate-900/75",
  accent: "border-sky-500/35 bg-sky-500/10",
  danger: "border-red-500/35 bg-red-950/20",
  warning: "border-amber-500/35 bg-amber-500/10",
  success: "border-emerald-500/35 bg-emerald-500/10",
  muted: "border-slate-800 bg-slate-950/70",
};

export default function Card({
  as: Component = "div",
  variant = "default",
  padding = "md",
  hover = false,
  className = "",
  children,
  ...props
}) {
  const hoverStyles = hover
    ? "hover:-translate-y-0.5 hover:border-sky-500/50 hover:shadow-[0_0_24px_-6px_rgba(56,189,248,0.28)]"
    : "";

  return (
    <Component
      className={`rounded-2xl border shadow-sm transition duration-150 ${VARIANT_MAP[variant] || VARIANT_MAP.default} ${
        PADDING_MAP[padding] ?? PADDING_MAP.md
      } ${hoverStyles} ${className}`}
      {...props}
    >
      {children}
    </Component>
  );
}
