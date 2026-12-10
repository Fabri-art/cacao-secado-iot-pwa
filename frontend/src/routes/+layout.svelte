<script lang="ts">
	import { onMount } from 'svelte';
	import type { Snippet } from 'svelte';
	import { pwaInfo } from 'virtual:pwa-info';
	import '../app.css';

	let { children }: { children: Snippet } = $props();

	onMount(async () => {
		if (!pwaInfo) return;
		try {
			const { registerSW } = await import('virtual:pwa-register');
			registerSW({
				immediate: true,
				onRegisteredSW(swUrl) {
					console.info('[PWA] Service Worker registrado:', swUrl);
				},
				onRegisterError(error) {
					console.warn('[PWA] Error registrando Service Worker:', error);
				}
			});
		} catch (err) {
			console.warn('[PWA] Registro de Service Worker omitido:', err);
		}
	});
</script>

{@render children()}
