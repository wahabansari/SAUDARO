<script lang="ts">
	import Field from '$lib/ui/rfq/FormField.svelte';
	import ConfirmDialog from './ConfirmDialog.svelte';
	import { Act } from '$lib/orders/act.svelte';
	import { cleanAmount, formatMoney, longDate } from '$lib/orders/format';
	import type { ProofT, StepT } from '$lib/orders/types';

	let { open = $bindable(), step, proof, choice = $bindable('received') }: { open: boolean; step: StepT; proof: ProofT; choice?: 'received' | 'different_amount' | 'not_received' } = $props();
	const act = new Act();
	let amount = $state('');
	let note = $state('');
	let local = $state<Record<string, string>>({});
	const errors = $derived<Record<string, string>>({ ...local, ...act.fields, ...(act.fields.received_amount ? { amount: act.fields.received_amount } : {}) });
	const label = $derived(choice === 'received' ? 'Confirm money received' : choice === 'different_amount' ? 'Confirm amount' : 'Tell the buyer');

	async function go() {
		local = {};
		const body: Record<string, unknown> = { decision: choice };
		if (choice === 'different_amount') {
			const a = cleanAmount(amount, step.currency);
			if (!a || Number(a) <= 0) local.amount = 'Enter the amount you received.';
			body.received_amount = a;
		}
		if (choice === 'not_received') {
			if (note.trim().length < 5 || note.trim().length > 500) local.note = 'Write 5 to 500 characters.';
			body.note = note.trim();
		}
		if (Object.keys(local).length) return;
		const ok = await act.run('POST', `payment-proofs/${proof.id}/decision`, body, choice === 'received' ? 'Payment confirmed' : choice === 'different_amount' ? 'Different amount recorded' : 'The buyer was told it did not arrive');
		if (ok) open = false;
	}
</script>

<ConfirmDialog bind:open title="Did the money arrive?" confirm={label} busy={act.busy} error={act.error} requestId={act.requestId} onconfirm={() => void go()}>
	<p class="od-note">Confirm only after you see the money. A receipt can be edited. Check your own bank statement.</p>
	<dl class="od-facts">
		<div><dt>Buyer says they paid</dt><dd class="od-num">{formatMoney(proof.amount, proof.currency)}</dd></div>
		<div><dt>Date</dt><dd>{longDate(proof.paid_on)}</dd></div>
		{#if proof.bank_reference}<div><dt>Reference</dt><dd class="od-mono">{proof.bank_reference}</dd></div>{/if}
	</dl>
	<fieldset class="od-choice"><legend>Your answer</legend>
		<label><input type="radio" bind:group={choice} value="received" /><span>Money received<small>The full amount is in my account</small></span></label>
		<label><input type="radio" bind:group={choice} value="different_amount" /><span>Different amount<small>A different amount arrived</small></span></label>
		<label><input type="radio" bind:group={choice} value="not_received" /><span>Not received<small>Nothing arrived yet</small></span></label>
	</fieldset>
	{#if choice === 'different_amount'}
		<Field label="Amount received" error={errors.amount}>{#snippet children({ id, invalid })}<div class="inp" class:bad={invalid}><input {id} inputmode="decimal" autocomplete="off" bind:value={amount} /><span class="sfx">{step.currency}</span></div>{/snippet}</Field>
	{:else if choice === 'not_received'}
		<Field label="Note for the buyer" error={errors.note} count={[note.length, 500]}>{#snippet children({ id, invalid })}<div class="inp ta" class:bad={invalid}><textarea {id} rows="3" maxlength="500" bind:value={note}></textarea></div>{/snippet}</Field>
	{/if}
</ConfirmDialog>
