<script lang="ts">
	import { invalidateAll } from '$app/navigation';
	import { page } from '$app/state';
	import { onMount } from 'svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	import Button from '$lib/ui/Button.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import Field from '$lib/ui/rfq/FormField.svelte';
	import OrderHeader from '$lib/ui/orders/OrderHeader.svelte';
	import MilestoneTracker from '$lib/ui/orders/MilestoneTracker.svelte';
	import TaskList from '$lib/ui/orders/TaskList.svelte';
	import ActivityList from '$lib/ui/orders/ActivityList.svelte';
	import ConfirmDialog from '$lib/ui/orders/ConfirmDialog.svelte';
	import RefundCard from '$lib/ui/orders/RefundCard.svelte';
	import StatusChip from '$lib/ui/orders/StatusChip.svelte';
	import { live } from '$lib/chat/live.svelte';
	import { call } from '$lib/rfq/client';
	import { Act } from '$lib/orders/act.svelte';
	import { CANCEL_REASONS, MILESTONES, TERMS, formatMoney, longDate, shortDate, dueText } from '$lib/orders/format';
	import { fmtQty } from '$lib/rfq/format';
	import type { ActivityT, TaskT } from '$lib/orders/types';

	let { data } = $props();
	const d = $derived(data.d);
	const o = $derived(d.order);
	const seller = $derived(o.my_side === 'seller');
	const write = $derived(data.role === 'owner' || data.role === 'admin' || data.role === 'sales');
	const admin = $derived(data.role === 'owner' || data.role === 'admin');
	const clock = $derived(new Date(d.server_time).getTime());
	const current = $derived(d.milestones.find((m) => m.status === 'current'));
	const open = $derived(!['completed', 'cancelled'].includes(o.status));
	const ship = $derived(d.shipment);
	const base = $derived(`/orders/${o.id}`);

	const act = new Act();
	type Dlg = 'production' | 'shipment' | 'inspection' | 'instructions' | 'ship' | 'delivered' | 'received' | 'cancel';
	let dlg = $state<Dlg | null>(null);
	let isOpen = $state(false);
	const show = (k: Dlg) => {
		act.reset();
		dlg = k;
		isOpen = true;
	};

	// forms
	let progress = $state(0);
	let note = $state('');
	let shp = $state({ booking_no: '', carrier: '', container_type: '', container_count: '', etd: '', eta: '', tracking_url: '' });
	let insp = $state({ inspector: '', date: '', place: '', result: '' });
	let instr = $state({ consignee: '', notify_party: '' });
	let ackUnpaid = $state(false);
	let ackIssues = $state(false);
	let reason = $state('seller_cannot_ship');
	let more = $state<ActivityT[]>([]);
	let before = $state<number | null>(null);
	let hasMore = $state<boolean | null>(null);

	function prefill(k: Dlg) {
		if (k === 'production') [progress, note] = [current?.code === 'production' ? (current.progress ?? 0) : 0, ''];
		if (k === 'shipment' && ship)
			shp = { booking_no: ship.booking_no ?? '', carrier: ship.carrier ?? '', container_type: ship.container_type ?? '', container_count: ship.container_count ? String(ship.container_count) : '', etd: ship.etd ?? '', eta: ship.eta ?? '', tracking_url: ship.tracking_url ?? '' };
		const i = d.milestones.find((m) => m.code === 'inspection');
		if (k === 'inspection') insp = { inspector: i?.inspector ?? '', date: i?.date ?? '', place: i?.place ?? '', result: i?.result ?? '' };
		if (k === 'instructions') instr = { consignee: ship?.consignee_name ?? '', notify_party: ship?.notify_party_name ?? '' };
		if (k === 'ship') [ackUnpaid, ackIssues] = [false, false];
		if (k === 'cancel') [reason, note] = ['seller_cannot_ship', ''];
		show(k);
	}
	async function submit() {
		let done: unknown = null;
		const id = o.id;
		if (dlg === 'production') done = await act.run('PATCH', `orders/${id}/production`, { progress: Number(progress), note: note.trim() || null }, 'Progress updated');
		else if (dlg === 'shipment') {
			const body: Record<string, unknown> = {};
			for (const [k, v] of Object.entries(shp)) if (v.trim()) body[k] = k === 'container_count' ? Number(v) : v.trim();
			done = await act.run('PUT', `orders/${id}/shipment`, body, 'Shipment details saved');
		} else if (dlg === 'inspection') done = await act.run('POST', `orders/${id}/inspection`, { inspector: insp.inspector.trim(), date: insp.date, place: insp.place.trim() || null, result: insp.result || null }, 'Inspection saved');
		else if (dlg === 'instructions') done = await act.run('POST', `orders/${id}/shipping-instructions`, { consignee: instr.consignee.trim(), notify_party: instr.notify_party.trim() }, 'Shipping instructions confirmed');
		else if (dlg === 'ship') done = await act.run('POST', `orders/${id}/ship`, { ack_unpaid: ackUnpaid, ack_issues: ackIssues }, 'Marked as shipped');
		else if (dlg === 'delivered') done = await act.run('POST', `orders/${id}/delivered`, undefined, 'Marked as delivered');
		else if (dlg === 'received') done = await act.run('POST', `orders/${id}/goods-received`, undefined, 'Thank you. The order is complete.');
		else if (dlg === 'cancel') done = await act.run('POST', `orders/${id}/cancel`, { reason, note: note.trim() || null }, 'Order cancelled');
		if (done) isOpen = false;
	}
	async function older() {
		const r = await call<{ items: ActivityT[]; next_before: number | null }>('GET', `orders/${o.id}/activity?before=${before ?? d.activity.at(-1)?.id ?? 0}`);
		more = [...more, ...r.items];
		before = r.next_before;
		hasMore = r.next_before !== null;
	}
	function taskHref(t: TaskT): string | null {
		if (t.kind === 'book_inspection') return `${base}?do=inspection`;
		if (t.kind === 'confirm_shipping_instructions') return `${base}?do=instructions`;
		if (['pay_milestone', 'confirm_payment'].includes(t.kind)) return `${base}/payments?step=${t.ref_id ?? ''}`;
		if (t.kind === 'send_refund' || t.kind === 'confirm_refund') return `${base}/payments`;
		if (['respond_dispute', 'decide_proposal'].includes(t.kind)) return `/disputes/${t.ref_id}`;
		return `${base}/documents${t.ref_id ? `?slot=${t.ref_id}` : ''}`;
	}
	let wait: ReturnType<typeof setTimeout> | undefined;
	onMount(() => {
		const want = page.url.searchParams.get('do');
		if ((want === 'inspection' || want === 'instructions') && !seller) prefill(want);
		return live.on((e) => {
			if (!['order.updated', 'payment.updated', 'document.updated', 'dispute.updated', 'resync'].includes(e.name)) return;
			if (e.data.order_id && e.data.order_id !== o.id) return;
			clearTimeout(wait);
			wait = setTimeout(() => void invalidateAll(), 400);
		});
	});
	const dayLeft = $derived(dueText(current?.due_at ?? null, clock));
	const needsUnpaid = $derived(act.code === 'UNPAID_STEP');
	const needsIssues = $derived(act.code === 'ISSUES_OPEN');
	const canShip = $derived(seller && write && ['confirmed', 'in_production'].includes(o.status) && !o.dispute_open);
	const canCancel = $derived(admin && ['confirmed', 'in_production'].includes(o.status) && !o.dispute_open);
</script>

<Meta title="{o.number} · Orders" description="Order tracking." noindex />

<div class="rq-page od-page"><div class="wrap">
	<OrderHeader order={o} tab="tracking" role={data.role}>
		{#snippet kids()}{#if canCancel}<Button variant="outline" onclick={() => prefill('cancel')}>Cancel order</Button>{/if}{/snippet}
	</OrderHeader>

	<div class="od-grid">
		<div class="od-main">
			<section class="card od-card" aria-label="Progress">
				<MilestoneTracker milestones={d.milestones} />
				{#if current}
					<div class="od-card tint" style="margin-top:8px">
						<div class="row" style="justify-content:space-between;flex-wrap:wrap"><h3>{current.code === 'production' ? 'Production: milling and packing' : MILESTONES[current.code] ?? current.code}</h3>{#if dayLeft.text}<span class="od-chip {dayLeft.tone}">{dayLeft.text}</span>{/if}</div>
						{#if current.code === 'production'}
							{@const pct = current.progress ?? 0}
							<div class="od-bar" role="progressbar" aria-valuenow={pct} aria-valuemin="0" aria-valuemax="100" aria-label="Production progress"><i style="transform:scaleX({pct / 100})"></i></div>
							<p class="od-note">{pct}% done</p>
						{/if}
						{#if current.note}<p class="od-note">{current.note}</p>{/if}
						{#if current.code === 'payment'}<p class="od-note">{seller ? 'Waiting for the buyer to pay, or for you to confirm the payment.' : 'Pay the next step and send your proof.'} <a href="{base}/payments">Open payments</a></p>{/if}
					</div>
				{/if}
				{#if write && open && !o.dispute_open}
					<div class="od-actions">
						{#if seller && ['confirmed', 'in_production'].includes(o.status)}<Button variant="outline" onclick={() => prefill('production')}>Update progress</Button>{/if}
						{#if seller}<Button variant="outline" onclick={() => prefill('shipment')}>{ship ? 'Edit shipment details' : 'Save shipment details'}</Button>{/if}
						{#if canShip}<Button onclick={() => prefill('ship')}>Mark shipped</Button>{/if}
						{#if seller && o.status === 'shipped'}<Button onclick={() => prefill('delivered')}>Mark delivered</Button>{/if}
						{#if !seller}<Button variant="outline" onclick={() => prefill('inspection')} >Inspection</Button><Button variant="outline" onclick={() => prefill('instructions')}>Shipping instructions</Button>{/if}
						{#if !seller && admin && ['shipped', 'delivered'].includes(o.status)}<Button onclick={() => prefill('received')}>Confirm goods received</Button>{/if}
					</div>
				{/if}
			</section>

			{#if d.tasks.length || d.waiting_on_other}
				<section class="card od-card" aria-label="What you need to do">
					<div class="row"><h2>What you need to do</h2>{#if d.tasks.length}<span class="od-chip w">{d.tasks.length}</span>{/if}</div>
					{#if d.tasks.length}<TaskList tasks={d.tasks} now={clock} href={taskHref} />{:else}<p class="od-note">Nothing for you right now.</p>{/if}
					{#if d.waiting_on_other}<p class="od-note">{d.waiting_on_other} {d.waiting_on_other === 1 ? 'task is' : 'tasks are'} waiting on the other side.</p>{/if}
				</section>
			{/if}

			{#if o.status === 'completed' && !seller && admin}
				<section class="card od-card tint"><h2>How was the deal?</h2><p class="od-note">Your review helps other buyers.</p><div><a class="btn btn-p" href="{base}/review">Write a review</a></div></section>
			{/if}

			<RefundCard refunds={data.refunds} side={o.my_side} role={data.role} />

			<div class="od-two">
				<section class="card od-card" aria-label="Order facts">
					<h2>The deal</h2>
					<dl class="od-facts">
						<div><dt>Order value</dt><dd class="od-num">{formatMoney(o.total, o.currency)}</dd></div>
						<div><dt>Price</dt><dd class="od-num">{formatMoney(o.unit_price, o.currency)} / {o.unit}</dd></div>
						<div><dt>Quantity</dt><dd>{fmtQty(o.quantity, o.unit)}</dd></div>
						<div><dt>Incoterm</dt><dd>{o.incoterm ?? 'Not set'}{o.discharge_port ? `, ${o.discharge_port}` : ''}</dd></div>
						<div><dt>Ship by</dt><dd>{o.ship_by ? longDate(o.ship_by) : 'Not set'}</dd></div>
						<div><dt>Payment terms</dt><dd>{o.payment_terms_text ?? TERMS[o.payment_terms] ?? o.payment_terms}</dd></div>
					</dl>
				</section>
				<section class="card od-card" aria-label="Shipment" id="shipment">
					<h2>Shipment</h2>
					{#if ship && (ship.booking_no || ship.carrier || ship.etd)}
						<dl class="od-facts">
							{#if ship.carrier}<div><dt>Carrier</dt><dd>{ship.carrier}</dd></div>{/if}
							{#if ship.booking_no}<div><dt>Booking</dt><dd class="od-mono">{ship.booking_no}</dd></div>{/if}
							{#if ship.container_count}<div><dt>Containers</dt><dd>{ship.container_count} {ship.container_type ?? ''}</dd></div>{/if}
							{#if ship.etd}<div><dt>ETD</dt><dd>{longDate(ship.etd)}</dd></div>{/if}
							{#if ship.eta}<div><dt>ETA</dt><dd>{longDate(ship.eta)}</dd></div>{/if}
							{#if ship.bl_number}<div><dt>Bill of lading</dt><dd class="od-mono">{ship.bl_number}</dd></div>{/if}
						</dl>
						{#if ship.tracking_url && /^https:\/\//.test(ship.tracking_url)}<a href={ship.tracking_url} rel="noopener noreferrer nofollow" target="_blank">Open carrier tracking</a>{/if}
					{:else}<p class="od-note">Not yet booked. The route shows after booking.</p>{/if}
					{#if ship?.shipping_instructions_confirmed_at}<p class="od-note">Shipping instructions confirmed on {shortDate(ship.shipping_instructions_confirmed_at)}.</p>{/if}
				</section>
			</div>

			{#if seller && write}
				<a class="card od-card" href="/invoices/new?order={o.id}" style="color:inherit;margin-bottom:16px"><h2>Invoice</h2><span class="od-note">Create a proforma or commercial invoice for this order, or open the ones you made.</span></a>
			{/if}
			<div class="od-two">
				<a class="card od-card" href="{base}/documents" style="color:inherit"><h2>Documents</h2><p class="od-big">{d.documents.done} of {d.documents.total} ready</p><span class="od-note">Open the checklist</span></a>
				<a class="card od-card" href="{base}/payments" style="color:inherit"><h2>Payments</h2><p class="od-big od-num">{formatMoney(d.payments.confirmed, d.payments.currency)} <small class="od-note">of {formatMoney(d.payments.total, d.payments.currency)} confirmed</small></p>{#if o.payment_on_hold}<StatusChip kind="step" status="on_hold" />{:else if d.payments.all_confirmed}<StatusChip kind="step" status="confirmed" />{/if}<span class="od-note">Saudaro records payment status. Funds move through your bank.</span></a>
			</div>
		</div>

		<aside class="od-side">
			<section class="card od-card"><h2>Activity</h2>
				<ActivityList items={[...d.activity, ...more]} />
				{#if hasMore !== false && d.activity.length >= 20}<Button variant="outline" onclick={() => void older()}>Show older</Button>{/if}
			</section>
			<section class="card od-card tint"><h3>Trade assurance</h3><p class="od-note">Report a problem any time before the order is completed. Goods count as accepted 7 days after delivery.</p></section>
		</aside>
	</div>
</div></div>

<ConfirmDialog
	bind:open={isOpen}
	title={{ production: 'Update production progress', shipment: 'Shipment details', inspection: 'Inspection', instructions: 'Shipping instructions', ship: 'Mark as shipped', delivered: 'Mark as delivered', received: 'Confirm goods received', cancel: 'Cancel this order' }[dlg ?? 'cancel']}
	confirm={{ production: 'Save progress', shipment: 'Save', inspection: 'Save', instructions: 'Confirm', ship: needsUnpaid || needsIssues ? 'Mark shipped anyway' : 'Mark shipped', delivered: 'Mark delivered', received: 'Yes, all good', cancel: 'Cancel order' }[dlg ?? 'cancel']}
	cancel={dlg === 'cancel' ? 'Keep order' : 'Cancel'}
	danger={dlg === 'cancel'}
	busy={act.busy}
	error={act.error}
	requestId={act.requestId}
	onconfirm={() => void submit()}
	text={dlg === 'delivered' ? 'This tells the buyer the goods arrived.' : dlg === 'received' ? 'Confirm only if the goods arrived and match the order. If something is wrong, report a problem instead. The order completes and payments close.' : dlg === 'cancel' ? 'The order is cancelled for both sides. Any payment already confirmed will be owed back as a refund by the seller.' : dlg === 'ship' ? 'The bill of lading must be uploaded first.' : undefined}
>
	{#if dlg === 'production'}
		<Field label="Progress" error={act.fields.progress}>{#snippet children({ id })}<div class="row g8"><input {id} type="range" min="0" max="100" bind:value={progress} style="flex:1" /><b class="od-num">{progress}%</b></div>{/snippet}</Field>
		<Field label="Note" optional error={act.fields.note} count={[note.length, 500]}>{#snippet children({ id })}<div class="inp ta"><textarea {id} rows="2" maxlength="500" bind:value={note}></textarea></div>{/snippet}</Field>
		<p class="od-note">Going down needs a note that says why.</p>
	{:else if dlg === 'shipment'}
		<div class="od-two">
			<Field label="Carrier" error={act.fields.carrier}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={shp.carrier} maxlength="80" /></div>{/snippet}</Field>
			<Field label="Booking number" error={act.fields.booking_no}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={shp.booking_no} maxlength="60" /></div>{/snippet}</Field>
			<Field label="Container type" optional error={act.fields.container_type}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={shp.container_type} maxlength="20" placeholder="40HC" /></div>{/snippet}</Field>
			<Field label="Containers" optional error={act.fields.container_count}>{#snippet children({ id })}<div class="inp"><input {id} inputmode="numeric" bind:value={shp.container_count} maxlength="3" /></div>{/snippet}</Field>
			<Field label="ETD" optional error={act.fields.etd}>{#snippet children({ id })}<div class="inp"><input {id} type="date" bind:value={shp.etd} /></div>{/snippet}</Field>
			<Field label="ETA" optional error={act.fields.eta}>{#snippet children({ id })}<div class="inp"><input {id} type="date" bind:value={shp.eta} min={shp.etd || undefined} /></div>{/snippet}</Field>
		</div>
		<Field label="Tracking link" optional hint="Starts with https://" error={act.fields.tracking_url}>{#snippet children({ id })}<div class="inp"><input {id} type="url" bind:value={shp.tracking_url} maxlength="300" /></div>{/snippet}</Field>
	{:else if dlg === 'inspection'}
		<Field label="Inspection company" error={act.fields.inspector}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={insp.inspector} maxlength="120" /></div>{/snippet}</Field>
		<div class="od-two">
			<Field label="Date" error={act.fields.date}>{#snippet children({ id })}<div class="inp"><input {id} type="date" bind:value={insp.date} /></div>{/snippet}</Field>
			<Field label="Place" optional error={act.fields.place}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={insp.place} maxlength="200" /></div>{/snippet}</Field>
		</div>
		{#if insp.date && insp.date <= new Date().toISOString().slice(0, 10)}
			<fieldset class="od-choice"><legend>Result</legend>
				{#each [['', 'Not known yet'], ['passed', 'Passed'], ['failed', 'Failed']] as [v, l] (v)}<label><input type="radio" bind:group={insp.result} value={v} /><span>{l}</span></label>{/each}
			</fieldset>
		{/if}
	{:else if dlg === 'instructions'}
		<Field label="Consignee" hint="Must match the letter of credit exactly" error={act.fields.consignee}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={instr.consignee} maxlength="200" /></div>{/snippet}</Field>
		<Field label="Notify party" error={act.fields.notify_party}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={instr.notify_party} maxlength="200" /></div>{/snippet}</Field>
	{:else if dlg === 'ship'}
		{#if needsUnpaid}<label class="row g8"><input type="checkbox" bind:checked={ackUnpaid} /> Some payments are not confirmed yet. Ship anyway.</label>{/if}
		{#if needsIssues}<label class="row g8"><input type="checkbox" bind:checked={ackIssues} /> Some document warnings are open. Ship anyway.</label>{/if}
	{:else if dlg === 'cancel'}
		<fieldset class="od-choice"><legend>Reason</legend>
			{#each Object.entries(CANCEL_REASONS) as [v, l] (v)}<label><input type="radio" bind:group={reason} value={v} /><span>{l}</span></label>{/each}
		</fieldset>
		<Field label="Details" optional error={act.fields.note} count={[note.length, 500]}>{#snippet children({ id })}<div class="inp ta"><textarea {id} rows="2" maxlength="500" bind:value={note}></textarea></div>{/snippet}</Field>
	{/if}
</ConfirmDialog>
