import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    host: 'localhost',
    proxy: Object.fromEntries(
      ['/api', '/docs', '/openapi.json'].map(path => [path, 'http://127.0.0.1:8000']),
    ),
  },
})
