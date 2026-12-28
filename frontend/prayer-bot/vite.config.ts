import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  // During development, pass API calls on to the FastAPI server.
  server: { proxy: { '/api': 'http://localhost:8000' } },
})
