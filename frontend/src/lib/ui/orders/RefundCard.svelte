<script lang="ts">
	import Button from '$lib/ui/Button.svelte';
	import Field from '$lib/ui/rfq/FormField.svelte';
	import StatusChip from './StatusChip.svelte';
	import ConfirmDialog from './ConfirmDialog.svelte';
	import FileDrop from './FileDrop.svelte';
	import { Act } from '$lib/orders/act.svelte';
	import { formatMoney, longDate } from '$lib/orders/format';
	import type { RefundT, Role, Side } from '$lib/orders/types';

	let { refunds, side, role }: { refunds: RefundT[]; side: Side; role: Role } = $props();
	const admin = $derived(role === 'owner' || role === 'admin');
	const act = new Act();
	let sentFor = $state<RefundT | null>(null);
	let sentOpen = $state(false);
	let date = $state(new Date().toISOString().slice(0, 10));
	let reference = $state('');
	let token = $state<string | null>(null);
	let fname = $state<string | null>(null);
	let sure = $state<{ r: RefundT; what: 'confirm' | 'dispute' } | null>(null);
	let sureOpen = $state(false);

	async function sent() {
		if (!sentFor) return;
		const ok = await act.run('POST', `refunds/${sentFor.id}/sent`, { sent_on: date, bank_reference: reference.trim() || null, file_token: token }, 'Refund recorded');
		if (ok) sentOpen = false;
	}
	async function decide() {
		if (!sure) return;
		const ok = await act.run('POST', `refunds/${sure.r.id}/${sure.what}`, undefined, sure.what === 'confirm' ? 'Refund confirmed' : 'The seller and Saudaro staff were told');
		if (ok) sureOpen = false;
	}
</script>

{#each refunds as r (r.id)}
	<section class="card od-card" aria-label="Refund">
		<div class="row" style="justify-content:space-between;flex-wrap:wrap"><h2>Refund of <span class="od-num">{formatMoney(r.amount, r.currency)}</span></h2><StatusChip kind="refund" status={r.status} /></div>
		<p class="od-note">The seller pays the refund directly. Saudaro does not send it.</p>
		{#if r.status === 'owed'}
			{#if side === 'seller'}
				<p>Send the refund from your bank, then record it here.</p>
				{#if admin}<div><Button onclick={() => { sentFor = r; act.reset(); token = null; fname = null; reference = ''; sentOpen = true; }}>Record the refund</Button></div>{/if}
			{:else}<p>Waiting for the seller to send the refund.</p>{/if}
		{:else if r.status === 'sent' || r.status === 'disputed'}
			<p>Sent{r.sent_on ? ` on ${longDate(r.sent_on)}` : ''}{r.bank_reference ? `, reference ${r.bank_reference}` : ''}.</p>
			{#if side === 'buyer' && admin}
				<div class="row g8" style="flex-wrap:wrap">
					<Button onclick={() => { sure = { r, what: 'confirm' }; act.reset(); sureOpen = true; }}>Confirm it arrived</Button>
					{#if r.status === 'sent'}<Button variant="outline" onclick={() => { sure = { r, what: 'dispute' }; act.reset(); sureOpen = true; }}>It did not arrive</Button>{/if}
				</div>
			{:else if r.status === 'disputed'}<p>The buyer says it did not arrive. Saudaro staff were told.</p>{/if}
		{:else}<p>Confirmed{r.confirmed_at ? ` on ${longDate(r.confirmed_at)}` : ''}.</p>{/if}
	</section>
{/each}

<ConfirmDialog bind:open={sentOpen} title="Record the refund" confirm="Save refund" busy={act.busy} error={act.error} requestId={act.requestId} onconfirm={() => void sent()}>
	<Field label="Date sent" error={act.fields.sent_on}>{#snippet children({ id })}<div class="inp"><input {id} type="date" bind:value={date} max={new Date().toISOString().slice(0, 10)} required /></div>{/snippet}</Field>
	<Field label="Bank reference" optional error={act.fields.bank_reference}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={reference} maxlength="100" autocomplete="off" /></div>{/snippet}</Field>
	<FileDrop purpose="refund" label="Bank receipt (optional)" bind:token bind:name={fname} error={act.fields.file_token} />
</ConfirmDialog>

<ConfirmDialog
	bind:open={sureOpen}
	title={sure?.what === 'confirm' ? 'Confirm the refund arrived' : 'The refund did not arrive'}
	text={sure?.what === 'confirm' ? 'Confirm only after you see the money in your own bank account.' : 'The seller and Saudaro staff will be told that the refund did not arrive.'}
	confirm={sure?.what === 'confirm' ? 'Yes, it arrived' : 'Tell the seller'}
	busy={act.busy}
	error={act.error}
	requestId={act.requestId}
	onconfirm={() => void decide()}
/>
