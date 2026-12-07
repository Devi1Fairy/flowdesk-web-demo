import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig(({ mode }) => ({
  plugins: [vue()],
  base: mode === 'pages' ? './' : '/',
  publicDir: mode === 'pages' ? '.pages-data' : false,
  server: {
    host: '127.0.0.1',
    proxy: { '/api': 'http://127.0.0.1:5087' },
  },
}))
