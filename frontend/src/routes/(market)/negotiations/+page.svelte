<script lang="ts">
	import { invalidateAll } from '$app/navigation';
	import { onMount } from 'svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	import { live } from '$lib/chat/live.svelte';
	import { fmtDateTime, fmtMoney, fmtQty } from '$lib/rfq/format';
	import Handshake from 'phosphor-svelte/lib/Handshake';

	let { data } = $props();
	const n = $derived(data.n);
	onMount(() => live.on((e) => ['offer.updated', 'resync'].includes(e.name) && void invalidateAll()));
</script>

<Meta title="Negotiations" description="Offers waiting for your answer, and the best price you have been given." noindex />

<div class="rq-page"><div class="wrap">
	<div class="ph">
	<nav class="crumb" aria-label="Breadcrumb"><a href="/">Home</a><span aria-hidden="true">›</span><b>Negotiations</b></nav>
	<div class="rq-head">
		<div><h1>Negotiations</h1><p>Offers going back and forth, and deals you agreed.</p></div>
		<a class="btn btn-o" href="/samples">Sample requests</a>
	</div>
	</div>
	<div class="nb-grid">
		<div class="card"><small class="muted">Active</small><b>{n.active}</b></div>
		<div class="card"><small class="muted">Waiting for you</small><b>{n.awaiting_you}</b></div>
		<div class="card"><small class="muted">Deals agreed</small><b>{n.deals}</b></div>
	</div>

	{#if n.best.length}
		<h2 class="h3">Best price per product</h2>
		<ul class="sm-list">
			{#each n.best as b (b.thread_id)}
				<li><a class="rq-card" href="/chats/{b.thread_id}"><b>{b.subject}</b><span class="meta"><span>{fmtMoney(b.price, b.currency)} / {b.unit}</span><span>{b.other_name}</span></span></a></li>
			{/each}
		</ul>
	{/if}

	<h2 class="h3" style="margin-top:24px">All negotiations</h2>
	{#if !n.items.length}
		<div class="card rq-empty"><Handshake size={36} weight="duotone" aria-hidden="true" /><h2>No negotiations yet</h2><p>When a store sends a quotation or you make an offer in a chat, it shows here.</p><a class="btn btn-p" href="/board">Browse the RFQ board</a></div>
	{:else}
		<ul class="sm-list">
			{#each n.items as r (r.thread_id)}
				<li>
					<a class="rq-card" href="/chats/{r.thread_id}">
						<span class="row g8"><b>{r.other.name}</b>{#if r.awaiting_you}<span class="chip ok">Your turn</span>{:else}<span class="chip">{r.status === 'deal' ? 'Deal agreed' : r.status === 'closed' ? 'Closed' : 'Waiting for them'}</span>{/if}</span>
						<span class="meta">
							{#if r.subject}<span>{r.subject}</span>{/if}
							{#if r.rfq_number}<span>{r.rfq_number}</span>{/if}
							{#if r.last_price}<span>{fmtMoney(r.last_price, r.currency)} · {fmtQty(r.qty, r.unit)}</span>{/if}
							{#if r.valid_until && r.status === 'open'}<span>Valid until {fmtDateTime(r.valid_until)}</span>{/if}
						</span>
					</a>
				</li>
			{/each}
		</ul>
	{/if}
</div></div>
