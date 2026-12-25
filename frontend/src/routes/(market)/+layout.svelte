<script lang="ts">
	import '$lib/styles/market.css';
	import '$lib/styles/rfq.css';
	import '$lib/styles/chat.css';
	import '$lib/styles/orders.css';
	import '$lib/styles/m5.css';
	import '$lib/styles/m6.css';
	import '$lib/styles/forms.css';
	import { onMount } from 'svelte';
	import { onNavigate } from '$app/navigation';
	import Header from '$lib/ui/market/Header.svelte';
	import Footer from '$lib/ui/market/Footer.svelte';
	import Overlays from '$lib/ui/market/Overlays.svelte';
	import PlanLimitDialog from '$lib/ui/m5/PlanLimitDialog.svelte';
	import { currency, saved } from '$lib/market/state.svelte';
	import { live } from '$lib/chat/live.svelte';

	let { data, children } = $props();
	$effect.pre(() => {
		currency.code = data.currency;
		currency.rates = data.rates;
	});
	onMount(() => {
		void saved.load(data.signedIn);
		if (!data.signedIn) return;
		live.start();
		return () => live.stop();
	});
	// Route changes cross-fade where the browser supports view transitions.
	onNavigate((nav) => {
		if (!document.startViewTransition || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
		return new Promise((resolve) => {
			document.startViewTransition(async () => {
				resolve();
				await nav.complete;
			});
		});
	});
</script>

<div class="shell">
	<Header signedIn={data.signedIn} categories={data.categories} who={data.who} />
	<main id="main">{@render children()}</main>
	<Footer />
</div>
<Overlays signedIn={data.signedIn} version={data.site?.cookie_notice_version ?? 1} />
<PlanLimitDialog />
