import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// In Docker the API is reachable as http://backend:8000; outside Docker, localhost.
const apiTarget = process.env.API_PROXY_TARGET ?? 'http://localhost:8000'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: '0.0.0.0',
    port: 5173,
    strictPort: true,
    // Same-origin proxy: the browser only ever talks to this server, so no CORS
    // is needed. changeOrigin=false keeps the Host header the backend allows.
    proxy: {
      '/api': { target: apiTarget, changeOrigin: false },
    },
    // File-change events don't cross Windows bind mounts; poll instead
    watch: { usePolling: true, interval: 300 },
  },
  build: {
    sourcemap: false, // don't ship source code to browsers in production
  },
})
