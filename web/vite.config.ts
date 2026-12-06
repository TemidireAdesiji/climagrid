import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  build: {
    outDir: '../src/climagrid/operations/static',
    emptyOutDir: true,
    license: { fileName: 'assets/third-party-licenses.txt' },
  },
  server: { proxy: { '/api': 'http://127.0.0.1:3000' } },
})
