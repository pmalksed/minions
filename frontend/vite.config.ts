import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Build to dist; FastAPI serves dist at "/". In dev, proxy /api to the backend.
export default defineConfig({
  plugins: [react()],
  base: '/',
  server: {
    port: 5174,
    proxy: {
      '/api': 'http://localhost:5173',
    },
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
  },
})
