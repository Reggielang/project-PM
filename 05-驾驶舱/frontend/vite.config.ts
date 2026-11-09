import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  plugins: [react()],
  base: '/static/ui/',
  build: { outDir: 'dist', manifest: true },
  server: {
    proxy: Object.fromEntries(['/api', '/auth', '/internal'].map((path) =>
      [path, { target: 'http://127.0.0.1:8000', changeOrigin: false }])),
  },
  test: { environment: 'jsdom', setupFiles: ['./src/test/setup.ts'], restoreMocks: true },
});
