import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  base: '/qrcode/',
  plugins: [react()],
  server: {
    host: 'localhost',
    proxy: Object.fromEntries(
      ['/api', '/qrcode/docs', '/openapi.json'].map(path => [path, 'http://127.0.0.1:8000']),
    ),
  },
})
