import { useEffect, useState } from 'react';
import { Chat } from './features/chat/Chat';
import { Dashboard } from './features/dashboard/Dashboard';
import { api } from './lib/apiClient';
import { formatDateTime, formatNumber } from './lib/format';
import type { Health } from './types/api';

export default function App() {
  const [health, setHealth] = useState<Health | null>(null);

  useEffect(() => {
    api
      .health()
      .then(setHealth)
      .catch(() => setHealth(null));
  }, []);

  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-4">
          <div>
            <h1 className="text-lg font-bold text-slate-900">
              <span className="text-rappi">Rappi</span> · Disponibilidad de Tiendas
            </h1>
            <p className="text-xs text-slate-500">
              Tiendas visibles (online) en el tiempo · dashboard + asistente
            </p>
          </div>
          {health && (
            <div className="text-right text-xs text-slate-500">
              <p>{formatNumber(health.data_points)} puntos</p>
              <p>
                {formatDateTime(health.data_from)} → {formatDateTime(health.data_to)}
              </p>
            </div>
          )}
        </div>
      </header>

      <main className="mx-auto grid max-w-7xl gap-6 px-4 py-6 lg:grid-cols-[1fr_380px]">
        <Dashboard />
        <div className="lg:h-[calc(100vh-7rem)] lg:sticky lg:top-6">
          <Chat />
        </div>
      </main>
    </div>
  );
}
