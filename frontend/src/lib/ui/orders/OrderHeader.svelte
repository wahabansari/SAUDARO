<script lang="ts">
	import ChatCircle from 'phosphor-svelte/lib/ChatCircle';
	import Warning from 'phosphor-svelte/lib/Warning';
	import StatusChip from './StatusChip.svelte';
	import type { OrderCore, Role } from '$lib/orders/types';
	import { formatMoney, longDate } from '$lib/orders/format';
	import { fmtQty } from '$lib/rfq/format';

	let { order, tab, role, kids }: { order: OrderCore; tab: 'tracking' | 'payments' | 'documents'; role: Role; kids?: import('svelte').Snippet } = $props();
	const buyer = $derived(order.my_side === 'buyer');
	const canReport = $derived(!['completed', 'cancelled'].includes(order.status) && (role === 'owner' || role === 'admin'));
	const base = $derived(`/orders/${order.id}`);
	const tabs = $derived<Array<[string, string, string]>>([
		['tracking', 'Tracking', base], ['payments', 'Payments', `${base}/payments`], ['documents', 'Documents', `${base}/documents`]
	]);
</script>

<nav class="crumb" aria-label="Breadcrumb"><a href="/orders">Orders</a><span aria-hidden="true">›</span><b>{order.number}</b></nav>
<div class="od-head">
	<div>
		<h1>{order.number} <StatusChip kind="order" status={order.status} /></h1>
		<p>{order.product_title}, {fmtQty(order.quantity, order.unit)} · {buyer ? 'Sold by' : 'Bought by'} {order.counterparty.store_name}{order.counterparty.city ? `, ${order.counterparty.city}` : ''} · Placed {longDate(order.created_at)}</p>
	</div>
	<div class="od-actions">
		{#if order.thread_id}<a class="btn btn-o" href="/chats/{order.thread_id}"><ChatCircle size={16} aria-hidden="true" weight="duotone" /> {buyer ? 'Message seller' : 'Message buyer'}</a>{/if}
		{#if canReport}<a class="btn btn-o" href="{base}/dispute/new"><Warning size={16} aria-hidden="true" weight="duotone" /> Report a problem</a>{/if}
		{@render kids?.()}
	</div>
</div>
<div class="od-tabs" role="navigation" aria-label="Order sections">
	{#each tabs as [key, text, href] (key)}<a {href} class:on={tab === key} aria-current={tab === key ? 'page' : undefined}>{text}</a>{/each}
</div>
{#if order.dispute_open}
	<div class="od-banner bad" role="status" style="margin-bottom:16px"><span><b>A problem is open on this order.</b> The next payment step is on hold on both sides.</span><a href="/disputes?order={order.id}">See the problem report</a></div>
{/if}
{#if order.status === 'cancelled'}
	<div class="od-banner bad" role="status" style="margin-bottom:16px"><span><b>This order was cancelled</b>{order.cancelled_by ? ` by the ${order.cancelled_by}` : ''}{order.cancel_reason ? `. Reason: ${order.cancel_reason.replace(/_/g, ' ')}` : ''}.</span></div>
{/if}
<span class="sr" aria-hidden="true">{formatMoney(order.total, order.currency)}</span>
