import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// BASE_PATH: where the app is served from - / unless it's a subpath (e.g.
// /grimsim/ in production; see docker-compose.prod.yml).
export default defineConfig({
  base: process.env.BASE_PATH || '/',
  plugins: [react()],
  server: {
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
    },
  },
})
