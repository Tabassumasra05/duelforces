// Lightweight SVG line chart for Codeforces and Duel rating history (no heavy chart library).

export default function RatingGraph({ points = [], title = "Rating History", emptyText = "No rating history yet." }) {
  if (!points || points.length === 0) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 text-center text-xs text-slate-500">
        {emptyText}
      </div>
    );
  }

  const width = 520;
  const height = 160;
  const padX = 36;
  const padY = 18;

  const ratings = points.map((p) => p.rating);
  const minR = Math.min(...ratings);
  const maxR = Math.max(...ratings);
  const span = Math.max(50, maxR - minR);

  const coords = points.map((p, idx) => {
    const x =
      points.length === 1
        ? width / 2
        : padX + (idx / (points.length - 1)) * (width - padX * 2);
    const y = height - padY - ((p.rating - minR) / span) * (height - padY * 2);
    return { x, y, ...p };
  });

  const polyline = coords.map((c) => `${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(" ");

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
      <div className="mb-2 flex items-center justify-between text-xs text-slate-400">
        <span className="font-medium text-slate-300">{title}</span>
        <span>
          Min {minR} • Max {maxR} • Latest <strong className="text-sky-400">{ratings[ratings.length - 1]}</strong>
        </span>
      </div>
      <svg viewBox={`0 0 ${width} ${height}`} className="h-36 w-full overflow-visible">
        <line x1={padX} y1={padY} x2={width - padX} y2={padY} stroke="#1e293b" strokeDasharray="3 3" />
        <line x1={padX} y1={height / 2} x2={width - padX} y2={height / 2} stroke="#1e293b" strokeDasharray="3 3" />
        <line x1={padX} y1={height - padY} x2={width - padX} y2={height - padY} stroke="#1e293b" strokeDasharray="3 3" />
        {coords.length > 1 && (
          <polyline fill="none" stroke="#38bdf8" strokeWidth="2.5" strokeLinejoin="round" points={polyline} />
        )}
        {coords.map((c, idx) => (
          <circle key={idx} cx={c.x} cy={c.y} r="3.5" fill="#e2e8f0" stroke="#38bdf8" strokeWidth="1.5">
            <title>{`${c.label || ""}: ${c.rating}`}</title>
          </circle>
        ))}
      </svg>
    </div>
  );
}
