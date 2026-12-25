<script lang="ts">
	import Dialog from '$lib/ui/rfq/Dialog.svelte';
	import FormField from '$lib/ui/rfq/FormField.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import Button from '$lib/ui/Button.svelte';
	import { ApiFail, call, describe, type FieldErrors } from '$lib/rfq/client';
	import { CURRENCIES, INCOTERMS, UNITS } from '$lib/rfq/format';
	import Select from '$lib/ui/Select.svelte';
	import type { OfferT } from '$lib/chat/types';
	import { toasts } from '$lib/market/state.svelte';

	interface Props {
		open: boolean;
		threadId: string;
		/** The offer being answered; its terms are the starting point. Null when nothing is pending. */
		base: OfferT | null;
		fallback?: { qty: string | null; unit: string | null };
		onsent: (o: OfferT) => void;
	}
	let { open = $bindable(), threadId, base, fallback, onsent }: Props = $props();

	let price = $state('');
	let currency = $state('USD');
	let qty = $state('');
	let unit = $state('MT');
	let incoterm = $state('FOB');
	let port = $state('');
	let terms = $state('');
	let lead = $state('');
	let hours = $state('48');
	let note = $state('');
	let busy = $state(false);
	let errors = $state<FieldErrors>({});
	let banner = $state<string | null>(null);
	let key = $state('');

	$effect(() => {
		if (!open) return;
		price = base?.price ?? '';
		currency = base?.currency ?? 'USD';
		qty = base?.qty ?? fallback?.qty ?? '';
		unit = base?.unit ?? fallback?.unit ?? 'MT';
		incoterm = base?.incoterm ?? 'FOB';
		port = base?.port ?? '';
		terms = base?.payment_terms ?? '';
		lead = base?.lead_time_days?.toString() ?? '';
		hours = '48'; note = ''; errors = {}; banner = null;
		key = crypto.randomUUID();
	});
	const unitOpts = $derived<Array<[string, string]>>((UNITS.includes(unit) ? UNITS : [unit, ...UNITS]).map((u) => [u, u]));
	const locked = $derived(Boolean(base)); // a counter keeps the currency and unit of the offer it answers
	const total = $derived(Number(price) > 0 && Number(qty) > 0 ? (Number(price) * Number(qty)).toLocaleString('en-US', { maximumFractionDigits: 2 }) : null);

	function check(): FieldErrors {
		const e: FieldErrors = {};
		if (!(Number(price) > 0)) e.price = 'Enter a price above 0.';
		if (!(Number(qty) > 0)) e.qty = 'Enter a quantity above 0.';
		const h = Number(hours);
		if (!Number.isInteger(h) || h < 1 || h > 336) e.valid_hours = 'Between 1 and 336 hours.';
		if (lead !== '' && (!Number.isInteger(Number(lead)) || Number(lead) < 0 || Number(lead) > 730)) e.lead_time_days = 'Whole days, 0 to 730.';
		return e;
	}
	async function send() {
		if (busy) return;
		banner = null;
		errors = check();
		if (Object.keys(errors).length) return;
		busy = true;
		try {
			const o = await call<OfferT>('POST', `threads/${threadId}/offers`, {
				price, currency, qty, unit: unit.trim(), incoterm, port: port || null, payment_terms: terms || null,
				lead_time_days: lead ? Number(lead) : null, valid_hours: Number(hours), note: note || null
			}, { 'idempotency-key': key });
			open = false;
			toasts.push(base ? 'Counter offer sent' : 'Offer sent');
			onsent(o);
		} catch (e) {
			if (e instanceof ApiFail) errors = e.fields;
			banner = describe(e);
		} finally {
			busy = false;
		}
	}
</script>

<Dialog bind:open title={base ? 'Send a counter offer' : 'Make an offer'} {busy} wide>
	<form class="contents" onsubmit={(e) => { e.preventDefault(); void send(); }} novalidate>
		<div class="body">
			<p class="muted sm">The other side can accept it, counter it, or let it expire. Sending a new offer replaces any offer waiting for an answer.</p>
			{#if banner}<Alert variant="error">{banner}</Alert>{/if}
			<div class="rq-two">
				<FormField label="Unit price" error={errors.price}>
					{#snippet children({ id, describedby, invalid })}
						<div class="inp" class:bad={invalid}><input {id} inputmode="decimal" autocomplete="off" bind:value={price} aria-describedby={describedby} aria-invalid={invalid} /><span class="sfx-s"><Select bare size="sm" label="Unit" value={unit} options={unitOpts} onchange={(v) => (unit = v)} disabled={locked} width="96px" align="end" /></span></div>
					{/snippet}
				</FormField>
				<FormField label="Currency" error={errors.currency}>
					{#snippet children({ id })}
						<div class="inp sel"><select {id} bind:value={currency} disabled={locked}>{#each CURRENCIES as c (c)}<option>{c}</option>{/each}</select></div>
					{/snippet}
				</FormField>
				<FormField label="Quantity" error={errors.qty}>
					{#snippet children({ id, describedby, invalid })}
						<div class="inp" class:bad={invalid}><input {id} inputmode="decimal" bind:value={qty} aria-describedby={describedby} aria-invalid={invalid} /></div>
					{/snippet}
				</FormField>
				<FormField label="Unit" error={errors.unit}>
					{#snippet children({ id })}<div class="inp"><input {id} value={unit} disabled /></div>{/snippet}
				</FormField>
				<FormField label="Incoterm" error={errors.incoterm}>
					{#snippet children({ id })}
						<div class="inp sel"><select {id} bind:value={incoterm}>{#each INCOTERMS as t (t)}<option>{t}</option>{/each}</select></div>
					{/snippet}
				</FormField>
				<FormField label="Port" optional error={errors.port}>
					{#snippet children({ id })}<div class="inp"><input {id} bind:value={port} maxlength="100" /></div>{/snippet}
				</FormField>
				<FormField label="Lead time (days)" optional error={errors.lead_time_days}>
					{#snippet children({ id, invalid })}<div class="inp" class:bad={invalid}><input {id} inputmode="numeric" bind:value={lead} /></div>{/snippet}
				</FormField>
				<FormField label="Valid for (hours)" error={errors.valid_hours}>
					{#snippet children({ id, invalid })}<div class="inp" class:bad={invalid}><input {id} inputmode="numeric" bind:value={hours} /></div>{/snippet}
				</FormField>
			</div>
			<FormField label="Payment terms" optional error={errors.payment_terms}>
				{#snippet children({ id })}<div class="inp"><input {id} bind:value={terms} maxlength="200" /></div>{/snippet}
			</FormField>
			<FormField label="Note" optional error={errors.note} count={[note.length, 500]}>
				{#snippet children({ id })}<div class="inp ta"><textarea {id} rows="2" bind:value={note} maxlength="500"></textarea></div>{/snippet}
			</FormField>
			{#if total}<div class="rq-sumline"><span class="muted">Total</span><b>{currency} {total}</b></div>{/if}
		</div>
		<footer>
			<Button variant="outline" onclick={() => (open = false)} disabled={busy}>Cancel</Button>
			<Button type="submit" loading={busy}>{base ? 'Send counter offer' : 'Send offer'}</Button>
		</footer>
	</form>
</Dialog>
