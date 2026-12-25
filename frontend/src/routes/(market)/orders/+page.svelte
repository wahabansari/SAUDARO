<script lang="ts">
	import ListSkeleton from '$lib/ui/ListSkeleton.svelte';
	import { navigating } from '$app/state';
	import { invalidateAll } from '$app/navigation';
	import { page } from '$app/state';
	import { onMount } from 'svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	import StatusChip from '$lib/ui/orders/StatusChip.svelte';
	import { live } from '$lib/chat/live.svelte';
	import { formatMoney, shortDate } from '$lib/orders/format';
	import { fmtQty } from '$lib/rfq/format';
	import Package from 'phosphor-svelte/lib/Package';

	let { data } = $props();
	const loading = $derived(Boolean(navigating.to?.url.pathname === '/orders'));
	const counts = $derived(data.page.counts);
	const TABS: Array<[string, string, number | undefined]> = $derived([
		['all', 'All', counts.all], ['action', 'Needs my action', undefined], ['active', 'In progress', counts.active],
		['shipped', 'Shipped', counts.shipped], ['completed', 'Completed', counts.completed], ['cancelled', 'Cancelled', counts.cancelled]
	]);
	const href = (tab: string, role = data.role) => {
		const p = new URLSearchParams();
		if (tab !== 'all') p.set('tab', tab);
		if (role) p.set('role', role);
		return `/orders${p.size ? `?${p}` : ''}`;
	};
	let wait: ReturnType<typeof setTimeout> | undefined;
	onMount(() =>
		live.on((e) => {
			if (!['order.updated', 'payment.updated', 'dispute.updated', 'resync'].includes(e.name)) return;
			clearTimeout(wait);
			wait = setTimeout(() => void invalidateAll(), 400);
		})
	);
	const more = $derived(data.page.next_cursor ? `${page.url.pathname}?${new URLSearchParams({ ...(data.tab !== 'all' ? { tab: data.tab } : {}), ...(data.role ? { role: data.role } : {}), cursor: data.page.next_cursor })}` : null);
</script>

<Meta title="Orders" description="Your orders, payments and documents." noindex />

<div class="rq-page od-page"><div class="wrap">
	<div class="ph">
	<nav class="crumb" aria-label="Breadcrumb"><a href="/">Home</a><span aria-hidden="true">›</span><b>Orders</b></nav>
	<div class="od-head">
		<div><h1>Orders</h1><p>Agreed deals, from payment to delivery. Saudaro records each step. Funds move through your bank.</p></div>
		<a class="btn btn-o" href="/disputes">Problem reports</a>
	</div>
	</div>
	<div class="od-tabs" role="navigation" aria-label="Order filters">
		{#each TABS as [key, label, n] (key)}<a href={href(key)} class:on={data.tab === key} aria-current={data.tab === key ? 'page' : undefined}>{label}{#if n !== undefined}<span class="n">{n}</span>{/if}</a>{/each}
	</div>
	<div class="rq-filters" role="group" aria-label="Role">
		{#each [['', 'Buying and selling'], ['buyer', 'Buying'], ['seller', 'Selling']] as [v, label] (v)}
			<a class="btn {data.role === v ? 'btn-p' : 'btn-o'}" href={href(data.tab, v)}>{label}</a>
		{/each}
	</div>

	{#if loading}
		<ListSkeleton kind="rows" count={5} />
	{:else if !data.page.items.length}
		<div class="card rq-empty">
			<Package size={36} weight="duotone" aria-hidden="true" />
			<h2>{data.tab === 'all' && !data.role ? 'No orders yet' : 'Nothing here'}</h2>
			<p>{data.tab === 'all' && !data.role ? 'Orders start when you accept an offer in a chat.' : 'No orders match this filter.'}</p>
			{#if data.tab === 'all' && !data.role}<a class="btn btn-p" href="/negotiations">Go to negotiations</a>{/if}
		</div>
	{:else}
		<ul class="od-rows">
			{#each data.page.items as o (o.id)}
				<li>
					<a class="od-row" href="/orders/{o.id}" data-sveltekit-preload-data="hover">
						<span><b>{o.number}</b><small>{o.product_title}, {fmtQty(o.quantity, o.unit)}</small></span>
						<span><b>{o.counterparty}</b><small>{o.my_side === 'buyer' ? 'You buy' : 'You sell'} · Updated {shortDate(o.updated_at)}</small></span>
						<span class="row g8" style="flex-wrap:wrap"><StatusChip kind="order" status={o.status} />{#if o.needs_action}<span class="od-chip w">Needs your action</span>{/if}{#if o.dispute_open}<span class="od-chip bad">Problem open</span>{/if}</span>
						<span class="r od-num"><b>{formatMoney(o.total, o.currency)}</b></span>
					</a>
				</li>
			{/each}
		</ul>
		{#if more}<p style="margin-top:16px;text-align:center"><a class="btn btn-o" href={more}>Show more</a></p>{/if}
	{/if}
</div></div>
