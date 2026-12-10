import { sveltekit } from '@sveltejs/kit/vite';
import tailwindcss from '@tailwindcss/vite';
import { SvelteKitPWA } from '@vite-pwa/sveltekit';
import { defineConfig } from 'vitest/config';

export default defineConfig({
	plugins: [
		tailwindcss(),
		sveltekit(),
		SvelteKitPWA({
			srcDir: './src',
			mode: 'production',
			strategies: 'generateSW',
			registerType: 'autoUpdate',
			kit: {
				adapterFallback: 'index.html'
			},
			manifest: {
				name: 'CacaoSecado San Martín',
				short_name: 'CacaoSecado',
				description:
					'Aplicación Offline-First de apoyo meteorológico para secado poscosecha de cacao al aire libre en San Martín, Perú.',
				start_url: '/',
				scope: '/',
				display: 'standalone',
				theme_color: '#003366',
				background_color: '#f8fafc',
				lang: 'es-PE',
				icons: [
					{
						src: '/pwa-192x192.svg',
						sizes: '192x192',
						type: 'image/svg+xml',
						purpose: 'any'
					},
					{
						src: '/pwa-512x512.svg',
						sizes: '512x512',
						type: 'image/svg+xml',
						purpose: 'any maskable'
					}
				]
			},
			workbox: {
				globPatterns: ['**/*.{js,css,html,ico,png,svg,webmanifest}'],
				navigateFallback: '/',
				cleanupOutdatedCaches: true
			},
			devOptions: {
				enabled: false
			}
		})
	],
	test: {
		include: ['src/**/*.{test,spec}.{js,ts}']
	}
});
