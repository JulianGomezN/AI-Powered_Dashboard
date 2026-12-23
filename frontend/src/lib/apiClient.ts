// Cliente de API tipado. Las rutas son relativas: en dev las proxya Vite,
// en producción las sirve el mismo FastAPI.

import type {
  ApiErrorResponse,
  ChatResponse,
  Drops,
  Health,
  Summary,
  Timeseries,
} from '../types/api';

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public code: string | null = null,
    public retryAfter: number | null = null,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let resp: Response;
  try {
    resp = await fetch(path, init);
  } catch {
    throw new ApiError('No se pudo conectar con el servidor.', 0);
  }
  if (!resp.ok) {
    let detail = `Error ${resp.status}`;
    let code: string | null = null;
    let retryAfter: number | null = null;
    try {
      const body = (await resp.json()) as Partial<ApiErrorResponse>;
      if (typeof body.detail === 'string') detail = body.detail;
      if (typeof body.error === 'string') code = body.error;
      if (
        typeof body.retry_after === 'number' &&
        Number.isFinite(body.retry_after) &&
        body.retry_after >= 0
      ) {
        retryAfter = Math.ceil(body.retry_after);
      }
    } catch {
      // respuesta sin cuerpo JSON
    }
    if (retryAfter === null) {
      const header = resp.headers.get('Retry-After');
      const seconds = header === null ? Number.NaN : Number(header);
      if (Number.isFinite(seconds) && seconds >= 0) retryAfter = Math.ceil(seconds);
    }
    throw new ApiError(detail, resp.status, code, retryAfter);
  }
  return (await resp.json()) as T;
}

function rangeQuery(from?: string, to?: string): string {
  const params = new URLSearchParams();
  if (from) params.set('from', from);
  if (to) params.set('to', to);
  const s = params.toString();
  return s ? `?${s}` : '';
}

export const api = {
  health: () => request<Health>('/health'),

  summary: (from?: string, to?: string) =>
    request<Summary>(`/api/metrics/summary${rangeQuery(from, to)}`),

  timeseries: (granularity: 'raw' | 'hour' | 'day', from?: string, to?: string) => {
    const params = new URLSearchParams();
    if (from) params.set('from', from);
    if (to) params.set('to', to);
    params.set('granularity', granularity);
    return request<Timeseries>(`/api/metrics/timeseries?${params.toString()}`);
  },

  drops: (from?: string, to?: string, threshold?: number) => {
    const params = new URLSearchParams();
    if (from) params.set('from', from);
    if (to) params.set('to', to);
    if (threshold != null) params.set('threshold', String(threshold));
    const s = params.toString();
    return request<Drops>(`/api/metrics/drops${s ? `?${s}` : ''}`);
  },

  chat: (message: string) =>
    request<ChatResponse>('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message }),
    }),
};
