// Original DuelForces SVG logo: two "< >" brackets facing like swords with a center lightning bolt.

export default function Logo({ size = 32, showText = true }) {
  return (
    <span className="inline-flex items-center gap-2.5 select-none">
      <svg
        width={size}
        height={size}
        viewBox="0 0 64 64"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
      >
        <rect width="64" height="64" rx="14" fill="#0f172a" stroke="#1e293b" strokeWidth="2" />
        {/* Left bracket sword */}
        <path
          d="M23 18L10 32L23 46"
          stroke="#38bdf8"
          strokeWidth="5"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <path d="M20 41L14 47" stroke="#38bdf8" strokeWidth="3.5" strokeLinecap="round" />
        {/* Right bracket sword */}
        <path
          d="M41 18L54 32L41 46"
          stroke="#38bdf8"
          strokeWidth="5"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <path d="M44 41L50 47" stroke="#38bdf8" strokeWidth="3.5" strokeLinecap="round" />
        {/* Center lightning bolt */}
        <path
          d="M34 15L25 34H32L30 49L39 30H32L34 15Z"
          fill="#e2e8f0"
          stroke="#38bdf8"
          strokeWidth="1.5"
          strokeLinejoin="round"
        />
      </svg>
      {showText && (
        <span className="text-lg font-bold tracking-tight text-slate-100">
          Duel<span className="text-sky-400">Forces</span>
        </span>
      )}
    </span>
  );
}
