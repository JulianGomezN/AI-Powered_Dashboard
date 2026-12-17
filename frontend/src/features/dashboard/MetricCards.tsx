import { formatDateTime, formatNumber } from '../../lib/format';
import type { Summary } from '../../types/api';

function Card({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</p>
      <p className="mt-1 text-2xl font-semibold text-slate-900">{value}</p>
      {hint && <p className="mt-1 text-xs text-slate-400">{hint}</p>}
    </div>
  );
}

export function MetricCards({ summary }: { summary: Summary }) {
  return (
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      <Card
        label="Actual"
        value={formatNumber(summary.current)}
        hint={summary.current_ts ? formatDateTime(summary.current_ts) : undefined}
      />
      <Card label="Máximo" value={formatNumber(summary.max)} />
      <Card label="Mínimo" value={formatNumber(summary.min)} />
      <Card label="Promedio" value={formatNumber(summary.avg)} hint={`${formatNumber(summary.count)} muestras`} />
    </div>
  );
}
