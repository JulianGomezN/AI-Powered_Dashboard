// Tipos compartidos que reflejan los modelos Pydantic del backend.

export interface Health {
  status: string;
  data_points: number;
  data_from: string | null;
  data_to: string | null;
}

export interface Summary {
  count: number;
  current: number | null;
  current_ts: string | null;
  max: number | null;
  min: number | null;
  avg: number | null;
}

export interface TimeseriesPoint {
  ts: string;
  value: number;
}

export interface Timeseries {
  granularity: 'raw' | 'hour' | 'day';
  points: TimeseriesPoint[];
}

export interface Drop {
  from_ts: string;
  to_ts: string;
  prev_value: number;
  value: number;
  delta: number;
  drop_pct: number;
}

export interface Drops {
  threshold: number;
  drops: Drop[];
}

export interface ToolCallInfo {
  tool: string;
  arguments: Record<string, unknown>;
}

export interface ChatResponse {
  answer: string;
  tool_calls_usados: ToolCallInfo[];
  llm_used: boolean;
}

export interface ApiErrorResponse {
  error: string;
  detail: string | null;
  retry_after?: number | null;
}
