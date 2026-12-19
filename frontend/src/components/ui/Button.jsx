// Shared Button component and buttonClass helper enforcing consistent primary/secondary/danger styling.

const VARIANTS = {
  primary:
    "bg-sky-500 text-slate-950 border border-sky-400/50 hover:bg-sky-400 shadow-sm",
  secondary:
    "border border-slate-700 bg-slate-900/80 text-slate-200 hover:border-sky-400/60 hover:bg-slate-800 hover:text-white",
  soft:
    "border border-sky-500/40 bg-sky-500/15 text-sky-300 hover:bg-sky-500/25 hover:text-sky-200",
  danger:
    "bg-red-600 text-white border border-red-500/50 hover:bg-red-500",
  dangerOutline:
    "border border-red-500/40 bg-transparent text-red-300 hover:bg-red-500/15 hover:text-red-200",
  ghost:
    "border border-transparent text-slate-300 hover:bg-slate-800/80 hover:text-white",
};

const SIZES = {
  xs: "px-2.5 py-1 text-xs rounded-lg gap-1.5",
  sm: "px-3.5 py-1.5 text-xs rounded-xl gap-1.5",
  md: "px-4 py-2 text-sm rounded-xl gap-2",
  lg: "px-5 py-2.5 text-sm rounded-xl gap-2",
};

export function buttonClass(variant = "primary", size = "md", extra = "") {
  return `inline-flex items-center justify-center font-semibold transition duration-150 disabled:cursor-not-allowed disabled:opacity-45 ${
    VARIANTS[variant] || VARIANTS.primary
  } ${SIZES[size] || SIZES.md} ${extra}`;
}

export default function Button({
  variant = "primary",
  size = "md",
  type = "button",
  className = "",
  children,
  ...props
}) {
  return (
    <button type={type} className={buttonClass(variant, size, className)} {...props}>
      {children}
    </button>
  );
}
