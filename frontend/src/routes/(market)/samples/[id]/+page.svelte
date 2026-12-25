<script lang="ts">
	import { invalidateAll } from '$app/navigation';
	import { onMount } from 'svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	import Dialog from '$lib/ui/rfq/Dialog.svelte';
	import Button from '$lib/ui/Button.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import { call, describe } from '$lib/rfq/client';
	import { live } from '$lib/chat/live.svelte';
	import { COURIER, SAMPLE_STATUS } from '$lib/chat/samples';
	import { fmtDate, fmtDateTime, fmtMoney, fmtQty } from '$lib/rfq/format';
	import { toasts } from '$lib/market/state.svelte';

	let { data } = $props();
	const s = $derived(data.s);
	const seller = $derived(s.i_am === 'seller');
	let busy = $state(false);
	let dlg = $state<'decline' | 'ship' | null>(null);
	let open = $state(false);
	let reason = $state('');
	let courier = $state('');
	let tracking = $state('');
	let error = $state<string | null>(null);

	onMount(() => live.on((e) => ['sample.updated', 'resync'].includes(e.name) && void invalidateAll()));

	async function act(action: string, body?: unknown, done = 'Updated') {
		busy = true;
		error = null;
		try {
			await call('POST', `samples/${s.id}/${action}`, body);
			open = false;
			toasts.push(done);
			await invalidateAll();
		} catch (e) {
			error = describe(e);
			if (!open) toasts.push(error);
		} finally {
			busy = false;
		}
	}
	const ask = (k: 'decline' | 'ship') => {
		dlg = k;
		error = null;
		open = true;
	};
</script>

<Meta title="Sample request" description="Status and delivery of a sample request." noindex />

<div class="rq-page"><div class="wrap" style="max-width:760px">
	<div class="ph">
	<nav class="crumb" aria-label="Breadcrumb"><a href="/samples">Samples</a><span aria-hidden="true">›</span><b>{s.product_title ?? 'Sample'}</b></nav>
	<div class="rq-head">
		<div><h1>{s.product_title ?? 'Sample request'}</h1><p>{s.i_am === 'buyer' ? 'Requested from' : 'Requested by'} {s.other.name} on {fmtDate(s.created_at)}</p></div>
		<span class="chip {SAMPLE_STATUS[s.status]?.tone}">{SAMPLE_STATUS[s.status]?.label ?? s.status}</span>
	</div>
	</div>

	<div class="card pad24 col" style="gap:14px">
		<dl class="kv">
			<dt>Quantity</dt><dd>{fmtQty(s.qty, s.unit)}</dd>
			<dt>Type</dt><dd>{s.type === 'paid' ? `Paid, ${fmtMoney(s.fee_amount, s.fee_currency)}` : 'Free'}</dd>
			<dt>Delivery</dt><dd>{COURIER[s.courier_mode] ?? s.courier_mode}</dd>
			{#if s.test_purpose}<dt>Test purpose</dt><dd>{s.test_purpose}</dd>{/if}
			{#if s.note}<dt>Note</dt><dd>{s.note}</dd>{/if}
			{#if s.decline_reason}<dt>Reason declined</dt><dd>{s.decline_reason}</dd>{/if}
			{#if s.courier}<dt>Courier</dt><dd>{s.courier}, tracking {s.tracking_no}</dd>{/if}
			{#if s.shipped_at}<dt>Shipped</dt><dd>{fmtDateTime(s.shipped_at)}</dd>{/if}
			{#if s.delivered_at}<dt>Delivered</dt><dd>{fmtDateTime(s.delivered_at)}</dd>{/if}
		</dl>
		{#if s.delivery}
			<div>
				<h2 class="h3">Delivery details</h2>
				<p>{s.delivery.company}, {s.delivery.contact}<br />{s.delivery.address}<br />{s.delivery.city}, {s.delivery.country}<br />{s.delivery.phone}</p>
			</div>
		{:else if seller}
			<Alert variant="info">The buyer’s delivery details show once you accept this request.</Alert>
		{/if}
		<div class="row g8" style="flex-wrap:wrap">
			<a class="btn btn-o" href="/chats/{s.thread_id}">Open chat</a>
			{#if seller && s.status === 'requested'}
				<Button onclick={() => void act('accept', undefined, 'Sample request accepted')} loading={busy}>Accept</Button>
				<Button variant="outline" onclick={() => ask('decline')}>Decline</Button>
			{/if}
			{#if seller && s.status === 'accepted'}<Button onclick={() => ask('ship')}>Add tracking and mark shipped</Button>{/if}
			{#if !seller && s.status === 'shipped'}<Button onclick={() => void act('delivered', undefined, 'Marked as delivered')} loading={busy}>It arrived</Button>{/if}
			{#if !seller && ['requested', 'accepted'].includes(s.status)}<Button variant="outline" onclick={() => void act('cancel', undefined, 'Request cancelled')} loading={busy}>Cancel request</Button>{/if}
		</div>
	</div>
</div></div>

<Dialog bind:open title={dlg === 'ship' ? 'Mark as shipped' : 'Decline this request'} {busy}>
	<div class="body">
		{#if error}<Alert variant="error">{error}</Alert>{/if}
		{#if dlg === 'ship'}
			<label class="lbl" for="co">Courier</label><div class="inp"><input id="co" bind:value={courier} maxlength="80" /></div>
			<label class="lbl" for="tr">Tracking number</label><div class="inp"><input id="tr" bind:value={tracking} maxlength="80" /></div>
		{:else}
			<label class="lbl" for="rs">Reason (optional)</label><div class="inp ta"><textarea id="rs" rows="3" maxlength="300" bind:value={reason}></textarea></div>
		{/if}
	</div>
	<footer>
		<Button variant="outline" onclick={() => (open = false)} disabled={busy}>Cancel</Button>
		{#if dlg === 'ship'}
			<Button onclick={() => void act('ship', { courier, tracking_no: tracking }, 'Marked as shipped')} loading={busy} disabled={!courier.trim() || !tracking.trim()}>Mark shipped</Button>
		{:else}
			<Button onclick={() => void act('decline', { reason: reason || null }, 'Request declined')} loading={busy}>Decline</Button>
		{/if}
	</footer>
</Dialog>
