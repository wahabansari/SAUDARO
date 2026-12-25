<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import Meta from '$lib/ui/market/Meta.svelte';
	import Countdown from '$lib/ui/rfq/Countdown.svelte';
	import { gate, toasts } from '$lib/market/state.svelte';
	import { CERTS, COUNTRY_LIST, INCOTERMS, countryOf, fmtMoney, fmtQty } from '$lib/rfq/format';
	import type { BoardItem } from '$lib/rfq/types';
	import Funnel from 'phosphor-svelte/lib/Funnel';
	import LockKey from 'phosphor-svelte/lib/LockKey';

	let { data } = $props();
	const f = $derived(data.filters);
	const categories = $derived(page.data.categories as Array<{ slug: string; name: string; children?: Array<{ slug: string; name: string }> }>);
	let more = $state<BoardItem[]>([]);
	let cursor = $state<string | null>(null);
	let loading = $state(false);
	let sheet = $state(false);
	$effect(() => {
		more = [];
		cursor = data.list.next_cursor;
	});
	// Guests see the first 10 rows. The rest is behind the sign in gate.
	const GUEST_ROWS = 10;
	const all = $derived([...data.list.items, ...more]);
	const items = $derived(data.signedIn ? all : all.slice(0, GUEST_ROWS));
	const gated = $derived(!data.signedIn && (all.length > GUEST_ROWS || cursor !== null));
	const active = $derived([f.category, f.country, f.incoterm].filter(Boolean).length);

	function go(patch: Record<string, string>) {
		const p = new URLSearchParams();
		for (const [k, v] of Object.entries({ ...f, ...patch })) if (v) p.set(k, v);
		void goto(`/board${p.size ? `?${p}` : ''}`, { replaceState: true, keepFocus: true, noScroll: true });
	}
	async function loadMore() {
		if (!cursor || loading) return;
		if (!data.signedIn) return gate.show('to see more RFQs');
		loading = true;
		try {
			const q = new URLSearchParams();
			for (const [k, v] of Object.entries(f)) if (v) q.set(k, v);
			q.set('cursor', cursor);
			const res = await fetch(`/api/v1/board?${q}`);
			if (res.status === 429) return gate.show('to see more RFQs');
			if (!res.ok) throw new Error(String(res.status));
			const next = await res.json();
			more = [...more, ...next.items];
			cursor = next.next_cursor;
		} catch {
			toasts.push('We could not load more. Please try again.');
		} finally {
			loading = false;
		}
	}
	const median = $derived(data.list.totals.median_hours_to_first_quote);
</script>

<Meta
	title="Open buying requests"
	description="Open requests for quotation from verified buyers. Send your best price. Buyer contact details stay hidden until you quote."
	noindex={Boolean(f.country || f.incoterm)}
	canonical={`${page.url.origin}/board${f.category ? `?category=${f.category}` : ''}`}
/>

<section class="band"><div class="wrap">
	<nav class="crumb" aria-label="Breadcrumb"><a href="/">Home</a><span aria-hidden="true">›</span><b>RFQ board</b></nav>
		<h1>Open buying requests</h1>
	<p class="muted" style="margin-top:8px;max-width:640px">Buyers post what they need. Verified stores send a quotation. Buyer contact details stay hidden until you quote.</p>
</div></section>

<div class="rq-page"><div class="wrap">
	<div class="rq-totals" style="margin-top:20px">
		<div class="card"><b style="font-size:22px">{data.list.totals.open_now}</b><div class="muted sm">open RFQs</div></div>
		<div class="card"><b style="font-size:22px">{data.list.totals.countries_asking}</b><div class="muted sm">countries asking</div></div>
		<div class="card"><b style="font-size:22px">{median === null ? 'Not enough data' : `${median} h`}</b><div class="muted sm">typical wait for a first quote</div></div>
	</div>

	<div class="rq-filters">
		<button type="button" class="btn btn-o rq-only-sm" onclick={() => (sheet = !sheet)} aria-expanded={sheet}><Funnel size={16} aria-hidden="true" weight="duotone" /> Filters{active ? ` (${active})` : ''}</button>
		<div class="rq-filter-set" class:open={sheet}>
			<label class="inp sel"><span class="sr-only">Category</span>
				<select value={f.category} onchange={(e) => go({ category: e.currentTarget.value })}>
					<option value="">All categories</option>
					{#each categories as c (c.slug)}<option value={c.slug}>{c.name}</option>{/each}
				</select>
			</label>
			<label class="inp sel"><span class="sr-only">Destination country</span>
				<select value={f.country} onchange={(e) => go({ country: e.currentTarget.value })}>
					<option value="">Any destination</option>
					{#each COUNTRY_LIST as c (c.code)}<option value={c.code}>{c.name}</option>{/each}
				</select>
			</label>
			<label class="inp sel"><span class="sr-only">Incoterm</span>
				<select value={f.incoterm} onchange={(e) => go({ incoterm: e.currentTarget.value })}>
					<option value="">Any Incoterm</option>
					{#each INCOTERMS as t (t)}<option value={t}>{t}</option>{/each}
				</select>
			</label>
			{#if active}<button type="button" class="btn btn-t" onclick={() => go({ category: '', country: '', incoterm: '' })}>Clear filters</button>{/if}
		</div>
	</div>

	{#if items.length === 0}
		<div class="card rq-empty">
			<h2>{active ? 'No RFQs match these filters' : 'No open RFQs right now'}</h2>
			<p>{active ? 'Try removing a filter.' : 'New requests appear here as buyers post them.'}</p>
			{#if active}<button type="button" class="btn btn-o" onclick={() => go({ category: '', country: '', incoterm: '' })}>Clear filters</button>{/if}
		</div>
	{:else}
		<div class="card rq-table">
			<table class="tbl">
				<thead><tr><th scope="col">RFQ</th><th scope="col">Product</th><th scope="col">Quantity</th><th scope="col" class="rq-hide-md">Destination</th><th scope="col" class="rq-hide-md">Incoterm</th><th scope="col">Quotes</th><th scope="col">Closes</th><th scope="col"><span class="sr-only">Open</span></th></tr></thead>
				<tbody>
					{#each items as r (r.number)}
						<tr class="rq-row">
							<td class="mono">{r.number}</td>
							<td><a class="name" href="/board/{r.number}">{r.product_name}</a>{#if r.category}<div class="muted xs">{r.category.name}</div>{/if}</td>
							<td>{fmtQty(r.quantity, r.unit)}</td>
							<td class="rq-hide-md">{countryOf(r.dest_country)}{r.dest_port ? `, ${r.dest_port}` : ''}</td>
							<td class="rq-hide-md">{r.incoterm ?? ''}</td>
							<td>{r.quote_count >= 5 ? '5+' : r.quote_count}</td>
							<td><Countdown until={r.quotes_due_at} /></td>
							<td><a class="btn btn-o btn-sm" href="/board/{r.number}">View</a></td>
						</tr>
					{/each}
				</tbody>
			</table>
		</div>
		<div class="rq-cards">
			{#each items as r (r.number)}
				<a class="rq-card" href="/board/{r.number}">
					<b>{r.product_name}</b>
					<div class="meta"><span>{r.number}</span><span>{fmtQty(r.quantity, r.unit)}</span><span>{countryOf(r.dest_country)}</span>{#if r.incoterm}<span>{r.incoterm}</span>{/if}</div>
					<div class="row" style="justify-content:space-between"><span class="muted xs">{r.quote_count >= 5 ? '5+' : r.quote_count} quotes</span><Countdown until={r.quotes_due_at} /></div>
					{#if r.target_price}<span class="xs muted">Target {fmtMoney(r.target_price, r.target_currency)}</span>{/if}
				</a>
			{/each}
		</div>
		<p class="muted sm" style="margin-top:12px">Buyer contact details stay hidden until you quote.</p>
		{#if gated}
			<div class="rq-gate">
				<span class="row g8"><LockKey size={20} weight="duotone" aria-hidden="true" /> Sign in to see more requests and to send a quotation.</span>
				<span class="row g8"><a class="btn btn-p" href="/login?next={encodeURIComponent(page.url.pathname + page.url.search)}">Sign in</a><a class="btn btn-o" href="/signup">Create account</a></span>
			</div>
		{:else if cursor}
			<div style="text-align:center;margin-top:20px"><button type="button" class="btn btn-o" onclick={loadMore} disabled={loading}>{loading ? 'Loading...' : 'Load more'}</button></div>
		{/if}
	{/if}
</div></div>

<style>
	.rq-only-sm { display: none; }
	.rq-filter-set { display: contents; }
	@media (max-width: 559px) {
		.rq-only-sm { display: inline-flex; }
		.rq-filter-set { display: none; flex-direction: column; width: 100%; gap: 10px; }
		.rq-filter-set.open { display: flex; }
	}
</style>
