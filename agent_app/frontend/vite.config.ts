
import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')

  return {
    plugins: [react()],
    server: {
      proxy: {
        '/api': {
          target: 'http://127.0.0.1:8001',
          changeOrigin: true,
          rewrite: (path) => path.replace(/^\/api/, ''),
          configure(proxy) {
            proxy.on('proxyReq', (proxyReq) => {
              const token = env.AGENTOPS_SERVICE_TOKEN

              if (token) {
                proxyReq.setHeader(
                  'Authorization',
                  `Bearer ${token}`
                )
              }
            })
          }
        }
      }
    }
  }
})
