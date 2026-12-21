import { defineConfig } from 'vite'
import { svelte } from '@sveltejs/vite-plugin-svelte'

// https://vite.dev/config/
// base './' so the production build loads from file:// inside the pywebview window.
export default defineConfig({
  plugins: [svelte()],
  base: './',
  server: {
    port: 5173,
    strictPort: true,
    // dev: proxy API + SSE to the local Python backend
    proxy: {
      '/api': 'http://127.0.0.1:8910',
      '/events': { target: 'http://127.0.0.1:8910', ws: false },
    },
  },
})
