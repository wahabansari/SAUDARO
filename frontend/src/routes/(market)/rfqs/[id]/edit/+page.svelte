<script lang="ts">
	import { page } from '$app/state';
	import Meta from '$lib/ui/market/Meta.svelte';
	import Wizard from '$lib/ui/rfq/Wizard.svelte';
	import Alert from '$lib/ui/Alert.svelte';

	let { data } = $props();
	const categories = $derived(page.data.categories as Array<{ slug: string; name: string; children: Array<{ slug: string; name: string }> }>);
	const canEdit = $derived(['owner', 'admin', 'sales'].includes(data.role));
</script>

<Meta title={data.rfq.status === 'draft' ? 'Continue your RFQ' : 'Edit RFQ'} description="Edit your request for quotation." noindex />

<div class="rq-page"><div class="wrap">
	<div class="ph">
	<nav class="crumb" aria-label="Breadcrumb"><a href="/">Home</a><span aria-hidden="true">›</span><a href="/rfqs">My RFQs</a><span aria-hidden="true">›</span><b>{data.rfq.status === 'draft' ? 'Draft' : data.rfq.number}</b></nav>
	<div class="rq-head"><div><h1>{data.rfq.status === 'draft' ? 'Continue your RFQ' : 'Edit RFQ'}</h1></div></div>
	</div>
	{#if !canEdit}
		<Alert variant="info">Your role can read this RFQ but cannot change it.</Alert>
	{:else}
		{#key data.rfq.id}<Wizard initial={data.rfq} {categories} canBilling={data.canBilling} />{/key}
	{/if}
</div></div>
