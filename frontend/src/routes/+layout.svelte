<script lang="ts">
	import '$lib/styles/tokens.css';
	import '$lib/styles/tailwind.css';
	import '$lib/styles/base.css';
	import '$lib/styles/m6.css';
	import '$lib/styles/design.css';
	import { onMount } from 'svelte';
	import { onNavigate } from '$app/navigation';
	import { installNativeEnhancer } from '$lib/ui/native/enhance';
	import { installInkbars } from '$lib/ui/inkbar';
	import '$lib/styles/forms.css';
	import SiteLoader from '$lib/ui/SiteLoader.svelte';
	import UploadTray from '$lib/ui/UploadTray.svelte';
	import StepUpModal from '$lib/ui/security/StepUpModal.svelte';
	let { children } = $props();
	// Smooth page switch: the browser cross-fades old and new page (the header stays put).
	onNavigate((nav) => {
		if (!document.startViewTransition || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
		if (!nav.from || !nav.to || nav.from.url.pathname === nav.to.url.pathname) return;
		if (nav.from.url.pathname.startsWith('/chats') && nav.to.url.pathname.startsWith('/chats')) return;
		return new Promise((resolve) => {
			document.startViewTransition(async () => {
				resolve();
				await nav.complete;
			});
		});
	});
	onMount(() => {
		const stopNative = installNativeEnhancer();
		const stopInk = installInkbars();
		return () => {
			stopNative();
			stopInk();
		};
	});
</script>

<SiteLoader />
<UploadTray />
<a class="skip" href="#main">Skip to content</a>
{@render children()}
<StepUpModal />
