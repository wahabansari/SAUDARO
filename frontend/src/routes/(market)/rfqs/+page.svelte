<script lang="ts">
	import ListSkeleton from '$lib/ui/ListSkeleton.svelte';
	import { navigating } from '$app/state';
	import { goto, invalidateAll } from '$app/navigation';
	import { onMount } from 'svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	import StatusChip from '$lib/ui/rfq/StatusChip.svelte';
	import Countdown from '$lib/ui/rfq/Countdown.svelte';
	import { fmtDate, fmtQty } from '$lib/rfq/format';
	import FileText from 'phosphor-svelte/lib/FileText';
	import Plus from 'phosphor-svelte/lib/Plus';

	let { data } = $props();
	const loading = $derived(Boolean(navigating.to?.url.pathname === '/rfqs'));
	const c = $derived(data.list.counts);
	const tabs = $derived([
		{ id: 'all', label: 'All', n: null as number | null },
		{ id: 'open', label: 'Open', n: c.open },
		{ id: 'quotes_received', label: 'Quotes received', n: c.quotes_received },
		{ id: 'draft', label: 'Drafts', n: c.draft },
		{ id: 'closed', label: 'Closed', n: c.closed }
	]);
	const href = (r: { id: string; status: string }) => (r.status === 'draft' ? `/rfqs/${r.id}/edit` : `/rfqs/${r.id}`);
	let text = $state('');
	$effect(() => {
		text = data.q;
	});
	let timer: ReturnType<typeof setTimeout>;
	const typed = () => {
		clearTimeout(timer);
		timer = setTimeout(() => {
			const p = new URLSearchParams();
			if (data.tab !== 'all') p.set('tab', data.tab);
			if (text.trim().length >= 2) p.set('q', text.trim());
			void goto(`/rfqs${p.size ? `?${p}` : ''}`, { replaceState: true, keepFocus: true, noScroll: true });
		}, 300);
	};
	// Quote counts change while the page is open: look again every 30 seconds while the tab is visible.
	onMount(() => {
		const t = setInterval(() => document.visibilityState === 'visible' && void invalidateAll(), 30_000);
		return () => clearInterval(t);
	});
	const everything = $derived(c.open + c.draft + c.closed === 0);
</script>

<Meta title="My RFQs" description="Your requests for quotation." noindex />

<div class="rq-page"><div class="wrap">
	<div class="ph">
	<nav class="crumb" aria-label="Breadcrumb"><a href="/">Home</a><span aria-hidden="true">›</span><b>My RFQs</b></nav>
	<div class="rq-head">
		<div><h1>My RFQs</h1><p>Post a request, compare quotations, and pick a store.</p></div>
		<a class="btn btn-p" href="/rfqs/new"><Plus size={16} weight="bold" aria-hidden="true" /> Post RFQ</a>
	</div>
	</div>

	{#if everything}
		<div class="card rq-empty">
			<FileText size={36} weight="duotone" aria-hidden="true" />
			<h2>You have not posted an RFQ yet</h2>
			<p>Tell verified stores what you need. They send quotations and you compare them side by side.</p>
			<a class="btn btn-p btn-lg" href="/rfqs/new">Post your first RFQ</a>
		</div>
	{:else}
		<div class="tabs rq-tabs" role="tablist" aria-label="RFQ status">
			{#each tabs as t (t.id)}
				<a href="/rfqs{t.id === 'all' ? '' : `?tab=${t.id}`}" class:on={data.tab === t.id} role="tab" aria-selected={data.tab === t.id}>{t.label}{#if t.n !== null}<span class="n">{t.n}</span>{/if}</a>
			{/each}
		</div>
		<div class="rq-filters" style="margin-top:16px">
			<label class="inp" style="max-width:320px;flex:1"><span class="sr-only">Search my RFQs</span><input type="search" placeholder="Search by product" bind:value={text} oninput={typed} maxlength="60" /></label>
		</div>

		{#if loading}
			<ListSkeleton kind="rows" count={5} />
		{:else if data.list.items.length === 0}
			<div class="card rq-empty"><h2>No RFQs here</h2><p>{data.q ? 'Nothing matches that search.' : 'Nothing in this tab yet.'}</p></div>
		{:else}
			<div class="card rq-table">
				<table class="tbl">
					<thead><tr><th scope="col">RFQ</th><th scope="col">Product</th><th scope="col">Quantity</th><th scope="col">Quotes</th><th scope="col">Closes</th><th scope="col">Status</th></tr></thead>
					<tbody>
						{#each data.list.items as r (r.id)}
							<tr class="rq-row">
								<td class="mono">{r.number ?? 'Draft'}</td>
								<td><a class="name" href={href(r)}>{r.product_name ?? 'Untitled RFQ'}</a></td>
								<td>{fmtQty(r.quantity, r.unit)}</td>
								<td>{r.quote_count}{#if r.awaiting_reply}<span class="tag b" style="margin-left:8px">{r.awaiting_reply} waiting</span>{/if}</td>
								<td>{#if r.status === 'open'}<Countdown until={r.quotes_due_at} />{:else}{fmtDate(r.quotes_due_at)}{/if}</td>
								<td><StatusChip status={r.status} /></td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
			<div class="rq-cards">
				{#each data.list.items as r (r.id)}
					<a class="rq-card" href={href(r)}>
						<div class="row" style="justify-content:space-between"><b>{r.product_name ?? 'Untitled RFQ'}</b><StatusChip status={r.status} /></div>
						<div class="meta"><span>{r.number ?? 'Draft'}</span><span>{fmtQty(r.quantity, r.unit)}</span><span>{r.quote_count} quotes</span>{#if r.status === 'open'}<Countdown until={r.quotes_due_at} />{/if}</div>
					</a>
				{/each}
			</div>
		{/if}
	{/if}
</div></div>
