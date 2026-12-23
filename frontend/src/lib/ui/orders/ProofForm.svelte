<script lang="ts">
	import Button from '$lib/ui/Button.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import Field from '$lib/ui/rfq/FormField.svelte';
	import FileDrop from './FileDrop.svelte';
	import { Act } from '$lib/orders/act.svelte';
	import { CURRENCIES } from '$lib/rfq/format';
	import { cleanAmount, formatMoney } from '$lib/orders/format';
	import type { StepT } from '$lib/orders/types';

	let { step, orderCurrency, orderDate, lc = false, onsent }: { step: StepT; orderCurrency: string; orderDate: string; lc?: boolean; onsent?: () => void } = $props();
	const act = new Act();
	const today = new Date().toISOString().slice(0, 10);
	let amount = $state('');
	let currency = $state('');
	let paidOn = $state(today);
	let reference = $state('');
	let token = $state<string | null>(null);
	let fname = $state<string | null>(null);
	let local = $state<Record<string, string>>({});
	$effect.pre(() => {
		if (amount === '') amount = step.amount;
		if (currency === '') currency = step.currency;
	});
	const errors = $derived<Record<string, string>>({ ...local, ...act.fields });
	const different = $derived(currency !== orderCurrency);

	async function submit(e: SubmitEvent) {
		e.preventDefault();
		local = {};
		const clean = cleanAmount(amount, currency);
		if (!clean || Number(clean) <= 0) local.amount = 'Enter an amount above 0.';
		if (!paidOn) local.paid_on = 'Choose the payment date.';
		else if (paidOn > today) local.paid_on = 'The payment date cannot be in the future.';
		else if (paidOn < orderDate) local.paid_on = `The payment cannot be before the order date, ${orderDate}.`;
		if (reference && !/^[\w\s\-/.]{1,60}$/.test(reference)) local.bank_reference = 'Use letters, digits, space and - _ / . only (60 characters).';
		if (!token) local.file_token = 'Add the receipt.';
		if (Object.keys(local).length) {
			document.getElementById(`pf-${Object.keys(local)[0]}-${step.id}`)?.focus();
			return;
		}
		const ok = await act.run('POST', `payment-steps/${step.id}/proofs`, { kind: lc ? 'lc_copy' : 'transfer', amount: clean, currency, paid_on: paidOn, bank_reference: reference.trim() || null, file_token: token }, 'Proof sent');
		if (ok) onsent?.();
	}
</script>

<form onsubmit={submit} class="col" style="gap:14px" novalidate autocomplete="off">
	{#if act.error}<Alert variant="error">{act.error}{#if act.requestId}<br /><small>Error code: <span class="od-mono">{act.requestId}</span></small>{/if}</Alert>{/if}
	<div class="od-two">
		<Field label="Amount" error={errors.amount}>
			{#snippet children({ invalid, describedby })}<div class="inp" class:bad={invalid}><input id="pf-amount-{step.id}" inputmode="decimal" autocomplete="off" bind:value={amount} aria-describedby={describedby} /><span class="sfx">{currency}</span></div>{/snippet}
		</Field>
		<Field label="Currency" error={errors.currency}>
			{#snippet children({ id })}<div class="inp"><select {id} bind:value={currency}>{#each CURRENCIES as c (c)}<option value={c}>{c}</option>{/each}</select></div>{/snippet}
		</Field>
	</div>
	{#if different}<p class="od-note">Different from the order currency. The seller confirms the amount received.</p>{/if}
	<div class="od-two">
		<Field label="Payment date" error={errors.paid_on}>
			{#snippet children({ invalid })}<div class="inp" class:bad={invalid}><input id="pf-paid_on-{step.id}" type="date" bind:value={paidOn} max={today} min={orderDate} /></div>{/snippet}
		</Field>
		<Field label={lc ? 'L/C number' : 'Bank reference'} optional error={errors.bank_reference}>
			{#snippet children({ invalid })}<div class="inp" class:bad={invalid}><input id="pf-bank_reference-{step.id}" bind:value={reference} maxlength="60" autocomplete="off" /></div>{/snippet}
		</Field>
	</div>
	<FileDrop purpose="proof" label={lc ? 'Copy of the letter of credit' : 'Receipt'} bind:token bind:name={fname} error={errors.file_token} />
	<div class="od-callout" role="note"><span>
		<b>Check before you pay</b>
		<ul><li>The account name must match the verified company name.</li><li>Never pay to a personal account.</li><li>Saudaro never changes bank details by message. Confirm changes by phone.</li></ul>
	</span></div>
	<div class="od-actions"><Button type="submit" loading={act.busy}>I have paid, send proof</Button></div>
	<p class="od-note">This step is {formatMoney(step.amount, step.currency)}. The seller checks their own bank before confirming.</p>
</form>
