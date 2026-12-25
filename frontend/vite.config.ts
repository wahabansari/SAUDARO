import { sveltekit } from '@sveltejs/kit/vite';
import tailwindcss from '@tailwindcss/vite';
import { defineConfig } from 'vitest/config';

export default defineConfig({
	plugins: [tailwindcss(), sveltekit()],
	// Each Phosphor icon is its own deep import. Letting Vite pre-bundle them one by one makes the dev server
	// re-optimise and reload the page every time a route imports a new icon, which looked like the loader repeating.
	optimizeDeps: {
		exclude: ['phosphor-svelte', 'bits-ui'],
		include: ['embla-carousel', 'embla-carousel-autoplay', 'zod', 'qrcode']
	},
	// Bits UI ships .svelte files: the server build has to compile them instead of loading them from node_modules.
	ssr: { noExternal: ['bits-ui'] },
	test: { include: ['src/**/*.test.ts'] }
});
