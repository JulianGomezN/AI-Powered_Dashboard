import { useCallback, useEffect, useState } from 'react';
import { ApiError, api } from '../../lib/apiClient';
import type { Drops, Summary, Timeseries } from '../../types/api';

export interface DashboardData {
  summary: Summary | null;
  timeseries: Timeseries | null;
  drops: Drops | null;
}

interface State {
  data: DashboardData;
  loading: boolean;
  error: string | null;
}

export interface Filters {
  from?: string;
  to?: string;
  granularity: 'raw' | 'hour' | 'day';
  threshold: number;
}

export function useDashboardData(filters: Filters) {
  const [state, setState] = useState<State>({
    data: { summary: null, timeseries: null, drops: null },
    loading: true,
    error: null,
  });

  const { from, to, granularity, threshold } = filters;

  const load = useCallback(() => {
    let cancelled = false;
    setState((s) => ({ ...s, loading: true, error: null }));
    Promise.all([
      api.summary(from, to),
      api.timeseries(granularity, from, to),
      api.drops(from, to, threshold),
    ])
      .then(([summary, timeseries, drops]) => {
        if (cancelled) return;
        setState({ data: { summary, timeseries, drops }, loading: false, error: null });
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        const message = err instanceof ApiError ? err.message : 'Error desconocido';
        setState((s) => ({ ...s, loading: false, error: message }));
      });
    return () => {
      cancelled = true;
    };
  }, [from, to, granularity, threshold]);

  useEffect(() => load(), [load]);

  return { ...state, reload: load };
}
