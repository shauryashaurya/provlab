import { defineConfig } from 'vite';
import { svelte } from '@sveltejs/vite-plugin-svelte';
// oxigraph locates its .wasm via import.meta.url, so the dev server must not pre-bundle it
export default defineConfig({
  plugins: [svelte()],
  // everything in data/ is served as static files, so no lesson data is bundled into the app
  publicDir: 'data',
  base: './',
  optimizeDeps: { exclude: ['oxigraph'] },
  build: { target: 'es2022' },
});
