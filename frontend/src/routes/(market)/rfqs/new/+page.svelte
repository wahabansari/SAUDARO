<script lang="ts">
	import { page } from '$app/state';
	import Meta from '$lib/ui/market/Meta.svelte';
	import Wizard from '$lib/ui/rfq/Wizard.svelte';
	import Alert from '$lib/ui/Alert.svelte';

	let { data } = $props();
	const categories = $derived(page.data.categories as Array<{ slug: string; name: string; children: Array<{ slug: string; name: string }> }>);
	const canPost = $derived(['owner', 'admin', 'sales'].includes(data.role));
</script>

<Meta title="Post an RFQ" description="Tell verified stores what you need." noindex />

<div class="rq-page"><div class="wrap">
	<div class="ph">
	<nav class="crumb" aria-label="Breadcrumb"><a href="/">Home</a><span aria-hidden="true">›</span><a href="/rfqs">My RFQs</a><span aria-hidden="true">›</span><b>Post RFQ</b></nav>
	<div class="rq-head"><div><h1>Post an RFQ</h1><p>Five short steps. We save your work as you go.</p></div></div>
	</div>
	{#if !canPost}
		<Alert variant="info">Your role can read RFQs but cannot post one. Ask an owner or admin.</Alert>
	{:else if categories.length === 0}
		<Alert variant="error">Could not load categories. Please reload the page.</Alert>
	{:else}
		{#if data.prefillGone}<Alert variant="warning">That link was already used or has expired. Start again from the calculator, or fill the form by hand.</Alert>{/if}
		<Wizard {categories} canBilling={data.canBilling} prefill={data.prefill} />
	{/if}
</div></div>
