import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  // Build into the backend folder, because the backend serves the page.
  build: { outDir: '../../backend/prayer-bot/dist', emptyOutDir: true },
  // During development, pass API calls on to the FastAPI server.
  server: { proxy: { '/api': 'http://localhost:8000' } },
})
