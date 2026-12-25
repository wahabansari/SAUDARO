<script lang="ts">
	import { goto, invalidateAll } from '$app/navigation';
	import { onMount } from 'svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	import { live } from '$lib/chat/live.svelte';
	import { SAMPLE_STATUS } from '$lib/chat/samples';
	import { fmtDate, fmtQty } from '$lib/rfq/format';
	import Flask from 'phosphor-svelte/lib/Flask';

	let { data } = $props();
	const tabs = [['', 'All'], ['requested', 'Requested'], ['accepted', 'Accepted'], ['shipped', 'Shipped'], ['delivered', 'Delivered'], ['declined', 'Declined']];
	onMount(() => live.on((e) => ['sample.updated', 'resync'].includes(e.name) && void invalidateAll()));
</script>

<Meta title="Sample requests" description="Samples you asked for and samples buyers asked you for." noindex />

<div class="rq-page"><div class="wrap">
	<div class="ph">
	<nav class="crumb" aria-label="Breadcrumb"><a href="/negotiations">Negotiations</a><span aria-hidden="true">›</span><b>Samples</b></nav>
	<div class="rq-head"><div><h1>Sample requests</h1><p>Ask a store for a sample, or answer buyers who asked you.</p></div></div>
	</div>
	<div class="tabs rq-tabs" role="tablist" aria-label="Status">
		{#each tabs as [id, label] (id)}
			<button type="button" role="tab" aria-selected={data.status === id} class:on={data.status === id} onclick={() => goto(id ? `/samples?status=${id}` : '/samples', { keepFocus: true })}>{label}</button>
		{/each}
	</div>
	{#if !data.list.items.length}
		<div class="card rq-empty"><Flask size={36} weight="duotone" aria-hidden="true" /><h2>No sample requests</h2><p>Open a product that offers samples and choose “Request a sample”.</p><a class="btn btn-p" href="/catalog">Browse products</a></div>
	{:else}
		<ul class="sm-list" style="margin-top:16px">
			{#each data.list.items as s (s.id)}
				<li><a class="rq-card" href="/samples/{s.id}">
					<span class="row g8"><b>{s.product_title ?? 'Sample'}</b><span class="chip {SAMPLE_STATUS[s.status]?.tone}">{SAMPLE_STATUS[s.status]?.label ?? s.status}</span></span>
					<span class="meta"><span>{s.i_am === 'buyer' ? 'From' : 'To'} {s.other.name}</span><span>{fmtQty(s.qty, s.unit)}</span><span>{s.type === 'paid' ? 'Paid' : 'Free'}</span><span>{fmtDate(s.created_at)}</span></span>
				</a></li>
			{/each}
		</ul>
	{/if}
</div></div>
