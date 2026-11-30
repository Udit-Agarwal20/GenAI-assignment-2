import { defineConfig } from 'vite'

const server = {
  host: '127.0.0.1',
  proxy: { '/api': 'http://127.0.0.1:8000' },
}

export default defineConfig({ server, preview: server })
