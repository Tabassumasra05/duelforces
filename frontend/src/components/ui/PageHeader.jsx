// Shared page header providing consistent title hierarchy, subtitle, icon, and action slot.

export default function PageHeader({ icon: Icon, title, subtitle, actions = null }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-4">
      <div className="space-y-1">
        <h1 className="flex items-center gap-2.5 text-2xl font-bold tracking-tight text-white sm:text-3xl">
          {Icon && <Icon className="h-6 w-6 shrink-0 text-sky-400" aria-hidden="true" />}
          <span>{title}</span>
        </h1>
        {subtitle && <p className="text-sm leading-relaxed text-slate-400">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}
