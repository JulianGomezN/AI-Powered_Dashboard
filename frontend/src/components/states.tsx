// Componentes de estado reutilizables: carga, error y vacío.

export function Loading({ label = 'Cargando…' }: { label?: string }) {
  return (
    <div className="flex items-center justify-center p-8 text-slate-500" role="status">
      <span className="animate-pulse">{label}</span>
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-red-700">
      <p className="font-medium">Ocurrió un error</p>
      <p className="text-sm">{message}</p>
      {onRetry && (
        <button
          onClick={onRetry}
          className="mt-2 rounded bg-red-600 px-3 py-1 text-sm text-white hover:bg-red-700"
        >
          Reintentar
        </button>
      )}
    </div>
  );
}

export function EmptyState({ label = 'No hay datos para mostrar.' }: { label?: string }) {
  return <div className="rounded-lg border border-slate-200 bg-white p-6 text-slate-500">{label}</div>;
}
