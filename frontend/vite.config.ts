import { sveltekit } from '@sveltejs/kit/vite';
import { defineConfig } from 'vitest/config';

export default defineConfig({
	plugins: [sveltekit()],
	// Each Phosphor icon is its own deep import. Letting Vite pre-bundle them one by one makes the dev server
	// re-optimise and reload the page every time a route imports a new icon, which looked like the loader repeating.
	optimizeDeps: {
		exclude: ['phosphor-svelte'],
		include: ['embla-carousel', 'embla-carousel-autoplay', 'zod', 'qrcode']
	},
	test: { include: ['src/**/*.test.ts'] }
});
