import { useRef, useState } from 'react';
import { ApiError, api } from '../../lib/apiClient';

const MAX_CHARS = 500;

interface Message {
  role: 'user' | 'assistant';
  text: string;
  meta?: string;
}

interface ChatError {
  message: string;
  retryAfter: number | null;
}

const SUGGESTIONS = [
  '¿Cuál fue el máximo de tiendas visibles el 2 de febrero?',
  '¿Hubo caídas el 9 de febrero?',
  'Dame el resumen general',
];

export function Chat() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<ChatError | null>(null);
  const listRef = useRef<HTMLDivElement>(null);

  const send = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || loading) return;
    setError(null);
    setMessages((m) => [...m, { role: 'user', text: trimmed }]);
    setInput('');
    setLoading(true);
    try {
      const resp = await api.chat(trimmed);
      const meta = resp.tool_calls_usados.length
        ? `herramientas: ${resp.tool_calls_usados.map((t) => t.tool).join(', ')}${
            resp.llm_used ? '' : ' · modo sin LLM'
          }`
        : resp.llm_used
          ? undefined
          : 'modo sin LLM';
      setMessages((m) => [...m, { role: 'assistant', text: resp.answer, meta }]);
      requestAnimationFrame(() => listRef.current?.scrollTo(0, listRef.current.scrollHeight));
    } catch (err: unknown) {
      setError(
        err instanceof ApiError
          ? { message: err.message, retryAfter: err.retryAfter }
          : { message: 'Error desconocido', retryAfter: null },
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <section className="flex h-full flex-col rounded-xl border border-slate-200 bg-white shadow-sm">
      <header className="border-b border-slate-100 px-4 py-3">
        <h2 className="text-sm font-semibold text-slate-700">Asistente de disponibilidad</h2>
        <p className="text-xs text-slate-400">Pregunta sobre los datos del dashboard.</p>
      </header>

      <div ref={listRef} className="flex-1 space-y-3 overflow-auto p-4">
        {messages.length === 0 && (
          <div className="space-y-2">
            <p className="text-sm text-slate-500">Prueba con:</p>
            {SUGGESTIONS.map((s) => (
              <button
                key={s}
                onClick={() => send(s)}
                className="block w-full rounded-lg border border-slate-200 px-3 py-2 text-left text-sm text-slate-600 hover:border-rappi hover:text-rappi"
              >
                {s}
              </button>
            ))}
          </div>
        )}
        {messages.map((m, i) => (
          <div key={i} className={m.role === 'user' ? 'text-right' : 'text-left'}>
            <div
              className={`inline-block max-w-[85%] rounded-2xl px-3 py-2 text-sm ${
                m.role === 'user'
                  ? 'bg-rappi text-white'
                  : 'bg-slate-100 text-slate-800'
              }`}
            >
              {m.text}
            </div>
            {m.meta && <p className="mt-1 text-[10px] text-slate-400">{m.meta}</p>}
          </div>
        ))}
        {loading && <p className="text-sm text-slate-400">Pensando…</p>}
      </div>

      {error && (
        <p role="alert" className="px-4 pb-2 text-xs text-red-600">
          {error.message}
          {error.retryAfter !== null &&
            ` Puedes intentarlo de nuevo en aproximadamente ${error.retryAfter} segundos.`}
        </p>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          void send(input);
        }}
        className="border-t border-slate-100 p-3"
      >
        <div className="flex gap-2">
          <input
            value={input}
            maxLength={MAX_CHARS}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Escribe tu pregunta…"
            className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-rappi focus:outline-none"
          />
          <button
            type="submit"
            disabled={loading || !input.trim()}
            className="rounded-lg bg-rappi px-4 py-2 text-sm font-medium text-white disabled:opacity-40"
          >
            Enviar
          </button>
        </div>
        <p className="mt-1 text-right text-[10px] text-slate-400">
          {input.length}/{MAX_CHARS}
        </p>
      </form>
    </section>
  );
}
