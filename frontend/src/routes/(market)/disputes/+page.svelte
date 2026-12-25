<script lang="ts">
	import { invalidateAll } from '$app/navigation';
	import { onMount } from 'svelte';
	import Scales from 'phosphor-svelte/lib/Scales';
	import Meta from '$lib/ui/market/Meta.svelte';
	import StatusChip from '$lib/ui/orders/StatusChip.svelte';
	import { live } from '$lib/chat/live.svelte';
	import { DISPUTE_KINDS, longDate } from '$lib/orders/format';

	let { data } = $props();
	let wait: ReturnType<typeof setTimeout> | undefined;
	onMount(() =>
		live.on((e) => {
			if (!['dispute.updated', 'resync'].includes(e.name)) return;
			clearTimeout(wait);
			wait = setTimeout(() => void invalidateAll(), 400);
		})
	);
</script>

<Meta title="Problem reports" description="Problems reported on your orders." noindex />

<div class="rq-page od-page"><div class="wrap">
	<div class="ph">
	<nav class="crumb" aria-label="Breadcrumb"><a href="/orders">Orders</a><span aria-hidden="true">›</span><b>Problem reports</b></nav>
	<div class="od-head"><div><h1>Problem reports</h1><p>Problems reported on your orders, and where each one stands.</p></div></div>
	</div>
	<div class="od-tabs" role="navigation" aria-label="Filter">
		<a href="/disputes" class:on={data.tab === 'open'} aria-current={data.tab === 'open' ? 'page' : undefined}>Open <span class="n">{data.counts.open}</span></a>
		<a href="/disputes?tab=resolved" class:on={data.tab === 'resolved'} aria-current={data.tab === 'resolved' ? 'page' : undefined}>Resolved <span class="n">{data.counts.resolved}</span></a>
	</div>
	{#if !data.items.length}
		<div class="card rq-empty"><Scales size={36} weight="duotone" aria-hidden="true" /><h2>Nothing here</h2><p>{data.tab === 'open' ? 'No problem is open on your orders.' : 'No problem has been resolved yet.'}</p></div>
	{:else}
		<ul class="od-rows">
			{#each data.items as d (d.id)}
				<li><a class="od-row" href={d.status === 'draft' ? `/orders/${d.order_id}/dispute/new` : `/disputes/${d.id}`}>
					<span><b>{d.number}</b><small>{d.order_number} · {DISPUTE_KINDS[d.kind] ?? d.kind}</small></span>
					<span><small>{d.my_side === d.raised_by ? 'You reported it' : 'Reported against you'}</small></span>
					<span><StatusChip kind="dispute" status={d.status} /></span>
					<span class="r od-note">{d.response_due_at && ['open'].includes(d.status) ? `Reply by ${longDate(d.response_due_at)}` : longDate(d.created_at)}</span>
				</a></li>
			{/each}
		</ul>
	{/if}
</div></div>
