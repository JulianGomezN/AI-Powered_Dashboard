import { useState } from 'react';
import { EmptyState, ErrorState, Loading } from '../../components/states';
import { AvailabilityChart } from './AvailabilityChart';
import { DropsList } from './DropsList';
import { MetricCards } from './MetricCards';
import type { Filters } from './useDashboardData';
import { useDashboardData } from './useDashboardData';

// Rango por defecto: un día representativo con datos (ver exploración).
const DEFAULT_FROM = '2026-02-01';
const DEFAULT_TO = '2026-02-02';

export function Dashboard() {
  const [filters, setFilters] = useState<Filters>({
    from: DEFAULT_FROM,
    to: DEFAULT_TO,
    granularity: 'hour',
    threshold: 0.05,
  });

  const { data, loading, error, reload } = useDashboardData(filters);

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-end gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <label className="flex flex-col text-xs font-medium text-slate-600">
          Desde
          <input
            type="date"
            value={filters.from ?? ''}
            onChange={(e) => setFilters((f) => ({ ...f, from: e.target.value || undefined }))}
            className="mt-1 rounded border border-slate-300 px-2 py-1 text-sm"
          />
        </label>
        <label className="flex flex-col text-xs font-medium text-slate-600">
          Hasta
          <input
            type="date"
            value={filters.to ?? ''}
            onChange={(e) => setFilters((f) => ({ ...f, to: e.target.value || undefined }))}
            className="mt-1 rounded border border-slate-300 px-2 py-1 text-sm"
          />
        </label>
        <label className="flex flex-col text-xs font-medium text-slate-600">
          Granularidad
          <select
            value={filters.granularity}
            onChange={(e) =>
              setFilters((f) => ({
                ...f,
                granularity: e.target.value as Filters['granularity'],
              }))
            }
            className="mt-1 rounded border border-slate-300 px-2 py-1 text-sm"
          >
            <option value="raw">Cruda (10s)</option>
            <option value="hour">Por hora</option>
            <option value="day">Por día</option>
          </select>
        </label>
        <label className="flex flex-col text-xs font-medium text-slate-600">
          Umbral de caída (%)
          <input
            type="number"
            min={1}
            max={99}
            value={Math.round(filters.threshold * 100)}
            onChange={(e) =>
              setFilters((f) => ({
                ...f,
                threshold: Math.min(99, Math.max(1, Number(e.target.value))) / 100,
              }))
            }
            className="mt-1 w-24 rounded border border-slate-300 px-2 py-1 text-sm"
          />
        </label>
      </div>

      {loading && <Loading label="Cargando métricas…" />}
      {error && !loading && <ErrorState message={error} onRetry={reload} />}

      {!loading && !error && (
        <>
          {data.summary && data.summary.count > 0 ? (
            <MetricCards summary={data.summary} />
          ) : (
            <EmptyState label="No hay datos en el rango seleccionado." />
          )}
          {data.timeseries && data.timeseries.points.length > 0 && (
            <AvailabilityChart data={data.timeseries} />
          )}
          {data.drops && <DropsList drops={data.drops} />}
        </>
      )}
    </section>
  );
}
