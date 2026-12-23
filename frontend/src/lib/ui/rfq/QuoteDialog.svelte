<script lang="ts">
	import Dialog from './Dialog.svelte';
	import FormField from './FormField.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import Button from '$lib/ui/Button.svelte';
	import { ApiFail, call, describe, upload, type FieldErrors } from '$lib/rfq/client';
	import { CURRENCIES, INCOTERMS, fmtMoney, fmtQty } from '$lib/rfq/format';
	import type { Quote } from '$lib/rfq/types';
	import { toasts } from '$lib/market/state.svelte';

	interface Rfq {
		id: string; number: string; product_name: string; quantity: string | null; unit: string | null;
		incoterm: string | null; payment_terms: string | null; dest_port: string | null; target_currency: string | null;
	}
	interface Props {
		open: boolean;
		rfq: Rfq;
		/** Set when the store already quoted: the form then revises that quotation. */
		revising?: string | null;
		link?: string | null;
		onsent: (q: Quote, revised: boolean) => void;
	}
	let { open = $bindable(), rfq, revising = null, link = null, onsent }: Props = $props();

	let price = $state('');
	let currency = $state('USD');
	let qty = $state('');
	let unit = $state('');
	let incoterm = $state('FOB');
	let port = $state('');
	let terms = $state('');
	let lead = $state('');
	let moq = $state('');
	let samples = $state('none');
	let days = $state('14');
	let note = $state('');
	let file = $state<File | null>(null);
	let busy = $state(false);
	let errors = $state<FieldErrors>({});
	let banner = $state<string | null>(null);
	let needsConfirm = $state(false);
	let confirmed = $state(false);

	// Start from the RFQ's own values each time the dialog opens.
	$effect(() => {
		if (!open) return;
		price = '';
		currency = rfq.target_currency ?? 'USD';
		qty = rfq.quantity ?? '';
		unit = rfq.unit ?? 'MT';
		incoterm = rfq.incoterm ?? 'FOB';
		port = rfq.dest_port ?? '';
		terms = rfq.payment_terms ?? '';
		lead = ''; moq = ''; samples = 'none'; days = '14'; note = ''; file = null;
		errors = {}; banner = null; needsConfirm = false; confirmed = false;
	});

	const total = $derived(Number(price) > 0 && Number(qty) > 0 ? (Number(price) * Number(qty)).toLocaleString('en-US', { maximumFractionDigits: 2 }) : null);
	const partial = $derived(rfq.quantity !== null && Number(qty) > 0 && Number(qty) < Number(rfq.quantity));
	const guard = $derived(/[\w.+-]+@[\w-]+\.[\w.]+|https?:\/\/|www\.|\+?\d[\d\s().-]{7,}\d/i.test(note));

	function check(): FieldErrors {
		const e: FieldErrors = {};
		if (!(Number(price) > 0)) e.price = 'Enter a price above 0.';
		if (!(Number(qty) > 0)) e.qty_available = 'Enter a quantity above 0.';
		if (!unit.trim()) e.unit = 'Enter a unit.';
		const d = Number(days);
		if (!Number.isInteger(d) || d < 1 || d > 60) e.valid_until = 'Validity is 1 to 60 days.';
		if (lead !== '' && (!Number.isInteger(Number(lead)) || Number(lead) < 1 || Number(lead) > 365)) e.lead_time_days = 'Whole days, 1 to 365.';
		if (note.length > 1000) e.note = 'Up to 1000 characters.';
		if (file && (file.type !== 'application/pdf' || file.size > 10_000_000)) e.file = 'Choose one PDF up to 10 MB.';
		return e;
	}

	async function send() {
		if (busy) return;
		banner = null;
		errors = check();
		if (Object.keys(errors).length) return;
		busy = true;
		const valid_until = new Date(Date.now() + Number(days) * 86_400_000).toISOString();
		try {
			let quote: Quote;
			if (revising) {
				quote = await call<Quote>('PATCH', `quotes/${revising}`, {
					price, currency, qty_available: qty, payment_terms: terms || null, valid_until, note: note || null,
					...(lead ? { lead_time_days: Number(lead) } : {}), confirm: confirmed
				});
			} else {
				quote = await call<Quote>('POST', `rfqs/${rfq.id}/quotes${link ? `?link=${encodeURIComponent(link)}` : ''}`, {
					price, currency, qty_available: qty, unit: unit.trim(), incoterm, port: port || null, payment_terms: terms || null,
					lead_time_days: lead ? Number(lead) : null, moq: moq || null, sample_policy: samples, valid_until, note: note || null,
					confirm: confirmed
				});
			}
			if (file) {
				try {
					quote = await upload<Quote>(`quotes/${quote.id}/file`, file);
				} catch (e) {
					toasts.push(`Quotation sent, but the PDF was not added. ${describe(e)}`);
				}
			}
			open = false;
			toasts.push(revising ? 'Quotation revised' : 'Quotation sent');
			onsent(quote, Boolean(revising));
		} catch (e) {
			if (e instanceof ApiFail) {
				errors = e.fields;
				if (e.code === 'QUOTE_OUT_OF_RANGE') {
					needsConfirm = true;
					banner = 'This price looks very different from the target. Check it.';
				} else banner = describe(e);
			} else banner = describe(e);
		} finally {
			busy = false;
		}
	}
</script>

<Dialog bind:open title={revising ? 'Revise your quotation' : `Send quotation for ${rfq.number}`} {busy} wide>
	<form class="contents" onsubmit={(e) => { e.preventDefault(); void send(); }} novalidate>
		<div class="body">
			<p class="muted sm">{rfq.product_name}, {fmtQty(rfq.quantity, rfq.unit)}. {revising ? 'Your old terms stay in the version history.' : 'The buyer sees your store name, price and terms.'}</p>
			{#if banner}<Alert variant={needsConfirm ? 'warning' : 'error'}>{banner}</Alert>{/if}
			<div class="rq-two">
				<FormField label="Unit price" error={errors.price}>
					{#snippet children({ id, describedby, invalid })}
						<div class="inp" class:bad={invalid}><input {id} inputmode="decimal" autocomplete="off" bind:value={price} aria-describedby={describedby} aria-invalid={invalid} /><span class="sfx">/ {unit || 'unit'}</span></div>
					{/snippet}
				</FormField>
				<FormField label="Currency" error={errors.currency}>
					{#snippet children({ id })}
						<div class="inp sel"><select {id} bind:value={currency}>{#each CURRENCIES as c (c)}<option>{c}</option>{/each}</select></div>
					{/snippet}
				</FormField>
				<FormField label="Quantity offered" error={errors.qty_available} hint={partial ? 'Less than the requested quantity.' : undefined}>
					{#snippet children({ id, describedby, invalid })}
						<div class="inp" class:bad={invalid}><input {id} inputmode="decimal" bind:value={qty} aria-describedby={describedby} aria-invalid={invalid} /></div>
					{/snippet}
				</FormField>
				<FormField label="Unit" error={errors.unit}>
					{#snippet children({ id })}
						<div class="inp"><input {id} bind:value={unit} maxlength="20" readonly={Boolean(revising)} /></div>
					{/snippet}
				</FormField>
				<FormField label="Incoterm" error={errors.incoterm}>
					{#snippet children({ id })}
						<div class="inp sel"><select {id} bind:value={incoterm} disabled={Boolean(revising)}>{#each INCOTERMS as t (t)}<option>{t}</option>{/each}</select></div>
					{/snippet}
				</FormField>
				<FormField label="Loading port" optional error={errors.port}>
					{#snippet children({ id })}
						<div class="inp"><input {id} bind:value={port} maxlength="100" readonly={Boolean(revising)} /></div>
					{/snippet}
				</FormField>
				<FormField label="Lead time (days)" optional error={errors.lead_time_days}>
					{#snippet children({ id, invalid })}
						<div class="inp" class:bad={invalid}><input {id} inputmode="numeric" bind:value={lead} /></div>
					{/snippet}
				</FormField>
				<FormField label="Valid for (days)" error={errors.valid_until}>
					{#snippet children({ id, invalid })}
						<div class="inp" class:bad={invalid}><input {id} inputmode="numeric" bind:value={days} /></div>
					{/snippet}
				</FormField>
			</div>
			<FormField label="Payment terms" optional error={errors.payment_terms}>
				{#snippet children({ id })}<div class="inp"><input {id} bind:value={terms} maxlength="200" /></div>{/snippet}
			</FormField>
			{#if !revising}
				<div class="rq-two">
					<FormField label="Minimum order" optional error={errors.moq}>
						{#snippet children({ id })}<div class="inp"><input {id} inputmode="decimal" bind:value={moq} /></div>{/snippet}
					</FormField>
					<FormField label="Samples" error={errors.sample_policy}>
						{#snippet children({ id })}
							<div class="inp sel"><select {id} bind:value={samples}><option value="none">Not offered</option><option value="free">Free</option><option value="paid">Paid</option></select></div>
						{/snippet}
					</FormField>
				</div>
			{/if}
			<FormField label="Message to the buyer" optional error={errors.note} count={[note.length, 1000]} hint={guard ? 'Phone numbers, emails and links are hidden until a deal is agreed.' : undefined}>
				{#snippet children({ id, describedby })}
					<div class="inp ta"><textarea {id} rows="3" bind:value={note} maxlength="1100" aria-describedby={describedby}></textarea></div>
				{/snippet}
			</FormField>
			<FormField label="Quotation PDF" optional error={errors.file} hint="One PDF, up to 10 MB.">
				{#snippet children({ id })}
					<input {id} type="file" accept="application/pdf" onchange={(e) => (file = e.currentTarget.files?.[0] ?? null)} />
				{/snippet}
			</FormField>
			{#if total}<div class="rq-sumline"><span class="muted">Total (for display only)</span><b>{currency} {total}</b></div>{/if}
			{#if needsConfirm}
				<label class="chk"><input type="checkbox" bind:checked={confirmed} /><span class="bx" aria-hidden="true"></span>I checked the price and want to send it</label>
			{/if}
		</div>
		<footer>
			<Button variant="outline" onclick={() => (open = false)} disabled={busy}>Cancel</Button>
			<Button type="submit" loading={busy} disabled={needsConfirm && !confirmed}>{revising ? 'Send revision' : 'Send quotation'}</Button>
		</footer>
	</form>
</Dialog>

<style>
	.contents { display: contents; }
</style>
