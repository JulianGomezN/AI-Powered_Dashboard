import { EmptyState } from '../../components/states';
import { formatDateTime, formatNumber } from '../../lib/format';
import type { Drops } from '../../types/api';

export function DropsList({ drops }: { drops: Drops }) {
  if (drops.drops.length === 0) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <h3 className="mb-2 text-sm font-semibold text-slate-700">Caídas detectadas</h3>
        <EmptyState label="No se detectaron caídas con el umbral actual." />
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <h3 className="mb-2 text-sm font-semibold text-slate-700">
        Caídas detectadas ({drops.drops.length}) · umbral {Math.round(drops.threshold * 100)}%
      </h3>
      <div className="max-h-72 overflow-auto">
        <table className="w-full text-left text-sm">
          <thead className="sticky top-0 bg-white text-xs uppercase text-slate-500">
            <tr>
              <th className="py-1 pr-2">Momento</th>
              <th className="py-1 pr-2">De</th>
              <th className="py-1 pr-2">A</th>
              <th className="py-1 pr-2">Caída</th>
            </tr>
          </thead>
          <tbody>
            {drops.drops.map((d) => (
              <tr key={d.to_ts} className="border-t border-slate-100">
                <td className="py-1 pr-2">{formatDateTime(d.to_ts)}</td>
                <td className="py-1 pr-2">{formatNumber(d.prev_value)}</td>
                <td className="py-1 pr-2">{formatNumber(d.value)}</td>
                <td className="py-1 pr-2 font-medium text-red-600">-{d.drop_pct}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
