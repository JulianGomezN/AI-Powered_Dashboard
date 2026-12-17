import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { formatNumber, formatTimeShort } from '../../lib/format';
import type { Timeseries } from '../../types/api';

export function AvailabilityChart({ data }: { data: Timeseries }) {
  const points = data.points.map((p) => ({ ts: p.ts, value: p.value }));

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <h3 className="mb-2 text-sm font-semibold text-slate-700">
        Tiendas visibles en el tiempo ({data.granularity})
      </h3>
      <ResponsiveContainer width="100%" height={320}>
        <LineChart data={points} margin={{ top: 8, right: 16, bottom: 8, left: 8 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#eef2f7" />
          <XAxis
            dataKey="ts"
            tickFormatter={formatTimeShort}
            minTickGap={48}
            tick={{ fontSize: 11 }}
          />
          <YAxis tickFormatter={(v: number) => formatNumber(v)} width={70} tick={{ fontSize: 11 }} />
          <Tooltip
            labelFormatter={(label: string) => formatTimeShort(label)}
            formatter={(value: number) => [formatNumber(value), 'tiendas']}
          />
          <Line
            type="monotone"
            dataKey="value"
            stroke="#ff4f00"
            strokeWidth={1.5}
            dot={false}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
