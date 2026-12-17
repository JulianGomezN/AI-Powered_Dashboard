import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// En desarrollo, proxyear /api y /health al backend FastAPI (puerto 8000).
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': 'http://localhost:8000',
      '/health': 'http://localhost:8000',
    },
  },
  build: {
    outDir: 'dist',
  },
});
