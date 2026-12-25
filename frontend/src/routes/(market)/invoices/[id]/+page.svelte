<script lang="ts">
	import { goto } from '$app/navigation';
	import { untrack } from 'svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	import Chip from '$lib/ui/m5/Chip.svelte';
	import Paper, { type PaperDoc } from '$lib/ui/m5/Paper.svelte';
	import ConfirmDialog from '$lib/ui/orders/ConfirmDialog.svelte';
	import Field from '$lib/ui/rfq/FormField.svelte';
	import ItemsEditor, { type Row } from '$lib/ui/m5/ItemsEditor.svelte';
	import { Act } from '$lib/orders/act.svelte';
	import { call } from '$lib/rfq/client';
	import { toasts } from '$lib/market/state.svelte';
	import { DOC_NAMES, EVENTS, plainDate, cleanDecimal } from '$lib/m5/format';
	import { formatMoney, dateTime } from '$lib/orders/format';

	let { data } = $props();
	const inv = $derived(data.inv);
	const can = (a: string) => inv.allowed_actions.includes(a);
	const issuer = $derived(inv.side === 'issuer');
	const doc = $derived<PaperDoc>({ ...inv, issuer: issuer ? data.me : 'Seller', order_number: null, bill_to_tax_no: inv.bill_to_tax_no, void: inv.status === 'void' });
	const seen = (k: string) => data.events.find((e) => e.kind === k);
	const steps = $derived([
		['created', 'Created', inv.created_at], ['sent', 'Sent', inv.sent_at],
		['viewed', 'Viewed', inv.first_viewed_at], ...(inv.doc_type === 'proforma' ? [['accepted', 'Accepted', inv.accepted_at]] : [['paid', 'Paid', inv.paid_at]])
	] as Array<[string, string, string | null]>);
	const extra = $derived(data.events.filter((e) => ['reminded', 'resent', 'overdue', 'expired', 'void', 'voided', 'credited', 'credit_note'].includes(e.kind)));

	let pdfNote = $state<string | null>(null);
	let pdfBusy = $state(false);
	async function openPdf() {
		pdfBusy = true;
		pdfNote = null;
		try {
			const r = await call<{ url: string }>('POST', `invoices/${inv.id}/pdf-link`);
			const w = window.open(r.url, '_blank', 'noopener,noreferrer');
			if (!w) pdfNote = r.url;
		} catch {
			pdfNote = 'We could not open the PDF. Try again.';
		} finally {
			pdfBusy = false;
		}
	}

	// dialogs, one Act each so that every dialog keeps its own idempotency key
	const accept = new Act(); const mark = new Act(); const voidA = new Act(); const credit = new Act(); const resend = new Act(); const dup = new Act();
	let dAccept = $state(false), dMark = $state(false), dVoid = $state(false), dCredit = $state(false), dResend = $state(false);
	let agree = $state(false);
	let paidOn = $state(new Date().toISOString().slice(0, 10));
	let note = $state('');
	let reason = $state('');
	let creditRows = $state<Row[]>([{ description: '', hs_code: '', quantity: '', unit: untrack(() => data.inv.items[0]?.unit ?? 'MT'), unit_price: '' }]);

	async function doAccept() { if (await accept.run('POST', `invoices/${inv.id}/accept`, undefined, 'Proforma accepted')) dAccept = false; }
	async function doMark() { if (await mark.run('POST', `invoices/${inv.id}/mark-paid`, { paid_on: paidOn || null, note: note.trim() || null }, 'Marked as paid')) dMark = false; }
	async function doVoid() { if (await voidA.run('POST', `invoices/${inv.id}/void`, { reason: reason.trim() }, 'Invoice voided')) { dVoid = false; reason = ''; } }
	async function doResend() { if (await resend.run('POST', `invoices/${inv.id}/resend`, undefined, 'Sent again')) dResend = false; }
	async function doCredit() {
		const out = await credit.run<{ id: string }>('POST', `invoices/${inv.id}/credit-note`, {
			reason: reason.trim(),
			items: creditRows.map((r) => ({ description: r.description.trim(), hs_code: r.hs_code.trim() || null, quantity: cleanDecimal(r.quantity) || r.quantity, unit: r.unit, unit_price: cleanDecimal(r.unit_price) || r.unit_price }))
		});
		if (out) { dCredit = false; toasts.push('Credit note draft created'); await goto(`/invoices/new?draft=${out.id}`); }
	}
	async function duplicate() {
		const out = await dup.run<{ id: string }>('POST', `invoices/${inv.id}/duplicate`);
		if (out) await goto(`/invoices/new?draft=${out.id}`);
	}
	const mayAccept = $derived(can('accept'));
</script>

<Meta title={`${inv.number ?? 'Draft'} · Invoices`} description="Invoice details." noindex />

<div class="rq-page od-page"><div class="wrap">
	<div class="ph">
	<nav class="crumb" aria-label="Breadcrumb"><a href="/">Home</a><span aria-hidden="true">›</span><a href="/invoices{issuer ? '' : '?view=received'}">Invoices</a><span aria-hidden="true">›</span><b>{inv.number ?? 'Draft'}</b></nav>
	<div class="od-head">
		<div>
			<h1>{inv.number ?? 'Draft'} <Chip status={inv.status} /></h1>
			<p>{DOC_NAMES[inv.doc_type]} · <b class="od-num">{formatMoney(inv.total, inv.currency)}</b> · {issuer ? 'To' : 'From'} <span dir="auto">{inv.bill_to_name ?? ''}</span></p>
		</div>
		<div class="od-actions">
			{#if can('download') || inv.has_pdf}<button class="btn btn-o" type="button" disabled={pdfBusy} onclick={openPdf}>{pdfBusy ? 'Opening…' : 'Download PDF'}</button>{/if}
			{#if issuer && can('duplicate')}<button class="btn btn-o" type="button" disabled={dup.busy} onclick={duplicate}>Duplicate</button>{/if}
			{#if issuer && can('resend')}<button class="btn btn-o" type="button" onclick={() => { resend.reset(); dResend = true; }}>Resend</button>{/if}
			{#if issuer && can('mark_paid') && !inv.order_id}<button class="btn btn-o" type="button" onclick={() => { mark.reset(); dMark = true; }}>Mark as paid</button>{/if}
			{#if issuer && can('credit_note')}<button class="btn btn-o" type="button" onclick={() => { reason = ''; credit.reset(); dCredit = true; }}>Create credit note</button>{/if}
			{#if issuer && can('void')}<button class="btn btn-o" type="button" onclick={() => { reason = ''; voidA.reset(); dVoid = true; }}>Void</button>{/if}
			{#if mayAccept}<button class="btn btn-p" type="button" onclick={() => { agree = false; accept.reset(); dAccept = true; }}>Accept proforma</button>
			{:else if !issuer && inv.doc_type === 'proforma' && ['sent', 'viewed'].includes(inv.status)}<span class="od-note">Ask an admin to accept</span>{/if}
		</div>
	</div>
	</div>
	{#if pdfNote}<div class="od-banner info" role="status">{#if pdfNote.startsWith('http')}<span>Your browser blocked the pop-up.</span><a href={pdfNote} target="_blank" rel="noopener noreferrer">Open PDF</a>{:else}{pdfNote}{/if}</div>{/if}
	<div style="display:flex;flex-direction:column;gap:8px;margin-bottom:16px">
		{#if inv.status === 'overdue'}<div class="od-banner warn">This invoice is overdue{inv.due_date ? ` since ${plainDate(inv.due_date)}` : ''}.</div>{/if}
		{#if inv.status === 'void'}<div class="od-banner bad">This invoice was voided{inv.void_reason ? `: ${inv.void_reason}` : ''}.</div>{/if}
		{#if inv.status === 'expired'}<div class="od-banner info">This proforma expired on {plainDate(inv.valid_until)}.</div>{/if}
		{#if inv.order_id && inv.doc_type === 'commercial' && inv.status !== 'paid' && issuer}<div class="od-banner info">Paid status follows the order. <a href="/orders/{inv.order_id}/payments">Open payments</a></div>{/if}
		{#if !issuer && inv.status !== 'void'}<div class="od-banner info">Pay as agreed in the order. Saudaro does not take payments.{#if inv.order_id} <a href="/orders/{inv.order_id}/payments">Open payments</a>{/if}</div>{/if}
		{#if inv.total_differs_reason}<div class="od-banner warn">The total differs from the order. Reason: <span dir="auto">{inv.total_differs_reason}</span></div>{/if}
		{#if inv.parent_invoice_id}<div class="od-banner info">Credit against <a href="/invoices/{inv.parent_invoice_id}">the original invoice</a>.</div>{/if}
	</div>

	<div class="iv-view">
		<div><Paper {doc} /></div>
		<aside class="od-side" style="position:static">
			<div class="card od-card">
				<h2>Status</h2>
				<ol class="iv-time" aria-label="Invoice history">
					{#each steps as [k, label, at] (k)}
						<li class:wait={!at}><span class="pt" aria-hidden="true"></span><span><b>{label}</b><small>{at ? dateTime(at) : 'Waiting'}</small></span></li>
					{/each}
					{#each extra as e (e.at + e.kind)}<li><span class="pt" aria-hidden="true"></span><span><b>{EVENTS[e.kind] ?? e.kind.replace(/_/g, ' ')}</b><small>{dateTime(e.at)}</small></span></li>{/each}
				</ol>
			</div>
			<div class="card od-card">
				<h2>Details</h2>
				<dl class="od-facts" style="grid-template-columns:1fr 1fr">
					<div><dt>Issued</dt><dd>{plainDate(inv.issue_date)}</dd></div>
					{#if inv.valid_until}<div><dt>Valid until</dt><dd>{plainDate(inv.valid_until)}</dd></div>{/if}
					{#if inv.due_date}<div><dt>Due</dt><dd>{plainDate(inv.due_date)}</dd></div>{/if}
					{#if inv.remind_before_days}<div><dt>Reminder</dt><dd>{inv.remind_before_days} days before</dd></div>{/if}
				</dl>
				{#if inv.order_id}<a href="/orders/{inv.order_id}">View the order</a>{/if}
				{#if inv.pdf_sha256}<p class="od-note">Document check: <span class="od-mono">{inv.pdf_sha256.slice(0, 12)}…</span></p>{/if}
			</div>
		</aside>
	</div>
</div></div>

<ConfirmDialog bind:open={dAccept} title="Accept proforma" confirm="Accept" busy={accept.busy} error={accept.error} requestId={accept.requestId} disabled={!agree} onconfirm={doAccept}>
	<label class="chk"><input type="checkbox" bind:checked={agree} /><span class="bx"></span><span>I accept this proforma on behalf of my company.</span></label>
</ConfirmDialog>
<ConfirmDialog bind:open={dResend} title="Send again" text="The client is told again. You can resend an invoice at most 3 times a day." confirm="Send again" busy={resend.busy} error={resend.error} requestId={resend.requestId} onconfirm={doResend} />
<ConfirmDialog bind:open={dMark} title="Mark as paid" confirm="Mark as paid" busy={mark.busy} error={mark.error} requestId={mark.requestId} onconfirm={doMark}>
	<Field label="Paid on" error={mark.fields.paid_on}>{#snippet children({ id })}<div class="inp"><input {id} type="date" bind:value={paidOn} max={new Date().toISOString().slice(0, 10)} min={inv.issue_date?.slice(0, 10)} /></div>{/snippet}</Field>
	<Field label="Note" optional count={[note.length, 300]} error={mark.fields.note}>{#snippet children({ id })}<div class="inp ta"><textarea {id} bind:value={note} maxlength="300" rows="2"></textarea></div>{/snippet}</Field>
</ConfirmDialog>
<ConfirmDialog bind:open={dVoid} title="Void invoice" text="The client will be told. A voided invoice cannot be used again." confirm="Void invoice" danger busy={voidA.busy} error={voidA.error} requestId={voidA.requestId} disabled={reason.trim().length < 5} onconfirm={doVoid}>
	<Field label="Reason" count={[reason.length, 300]} error={voidA.fields.reason}>{#snippet children({ id, invalid })}<div class="inp ta" class:bad={invalid}><textarea {id} bind:value={reason} maxlength="300" rows="3"></textarea></div>{/snippet}</Field>
</ConfirmDialog>
<ConfirmDialog bind:open={dCredit} title="Create credit note" text="Enter what you credit back. The credit note starts as a draft that you review and send." confirm="Create draft" busy={credit.busy} error={credit.error} requestId={credit.requestId} disabled={reason.trim().length < 5} onconfirm={doCredit}>
	<Field label="Reason" count={[reason.length, 300]} error={credit.fields.reason}>{#snippet children({ id, invalid })}<div class="inp ta" class:bad={invalid}><textarea {id} bind:value={reason} maxlength="300" rows="2"></textarea></div>{/snippet}</Field>
	<ItemsEditor bind:items={creditRows} currency={inv.currency} errors={credit.fields} />
</ConfirmDialog>
