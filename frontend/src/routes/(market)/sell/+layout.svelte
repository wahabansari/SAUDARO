<script lang="ts">
	import { page } from '$app/state';
	import Meta from '$lib/ui/market/Meta.svelte';
	import Alert from '$lib/ui/Alert.svelte';

	let { data, children } = $props();
	const tabs = [['', 'Overview'], ['store', 'Store'], ['products', 'Products'], ['certificates', 'Certificates'], ['verification', 'Verification']];
	const here = $derived(page.url.pathname.split('/')[2] ?? '');
</script>

<Meta title="Seller area" description="Set up your store, products, certificates and verification." noindex />

<div class="rq-page"><div class="wrap">
	<div class="ph">
		<nav class="crumb" aria-label="Breadcrumb"><a href="/">Home</a><span aria-hidden="true">›</span><b>Seller area</b></nav>
	<div class="rq-head"><div><h1>Seller area</h1><p>{data.me.company?.legal_name ?? ''}</p></div>{#if data.store?.slug && data.store.status === 'published'}<a class="btn btn-o" href="/s/{data.store.slug}">View public store</a>{/if}</div>
	</div>
	{#if !data.isSeller}
		<div class="card rq-empty"><h2>Selling needs an exporter company</h2><p>Your company is registered as an importer. Change its business type to “Exporter” or “Importer and exporter” to open a store.</p><a class="btn btn-p" href="/account/company">Open company settings</a></div>
	{:else}
		<nav class="tabs ac-tabs" aria-label="Seller area">{#each tabs as [id, label] (id)}<a href="/sell{id ? `/${id}` : ''}" class:on={here === id} aria-current={here === id ? 'page' : undefined}>{label}</a>{/each}</nav>
		{#if data.role === 'viewer'}<div style="margin-top:16px"><Alert variant="info">You can look but not change anything. Ask an owner or admin for a different role.</Alert></div>{/if}
		<div class="ac-body wide">{@render children()}</div>
	{/if}
</div></div>
