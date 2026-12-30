import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react()],
  server: {
    // The browser only ever talks to the website's own address, so no CORS setup is needed.
    proxy: { '/api': { target: process.env.API_ORIGIN ?? 'http://localhost:8000' } },
  },
  test: {
    environment: 'jsdom',
    setupFiles: './src/test/setup.ts',
  },
})
