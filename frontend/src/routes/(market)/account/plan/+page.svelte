<script lang="ts">
	import Meta from '$lib/ui/market/Meta.svelte';
	import Meter from '$lib/ui/m5/Meter.svelte';
	import PlanCards from '$lib/ui/m5/PlanCards.svelte';
	import ConfirmDialog from '$lib/ui/orders/ConfirmDialog.svelte';
	import Field from '$lib/ui/rfq/FormField.svelte';
	import { Act } from '$lib/orders/act.svelte';
	import { plainDate, REQUEST_STATUS } from '$lib/m5/format';

	let { data } = $props();
	const p = $derived(data.mePlan);
	const u = $derived(p.usage);
	const act = new Act();
	let want = $state<string | null>(null);
	let dlg = $state(false);
	let noteText = $state('');
	const request = $derived(p.request);
	const pending = $derived(request && ['pending', 'awaiting_payment'].includes(request.status) ? request : null);
	function ask(code: string) { want = code; noteText = ''; act.reset(); dlg = true; }
	async function send() {
		const ok = await act.run('POST', 'plan-requests', { plan_code: want, contact_note: noteText.trim() || null }, 'Request sent');
		if (ok) dlg = false;
	}
	const cancel = new Act();
	async function withdraw() { if (request) await cancel.run('DELETE', `plan-requests/${request.id}`, undefined, 'Request withdrawn'); }
</script>

<Meta title="Plan" description="Your plan, usage and plan requests." noindex />

<section class="card ac-card">
	<h2>Your plan: {p.plan.name}</h2>
	<p class="muted">{#if p.plan.source === 'grant'}Given by Saudaro{:else if p.plan.source === 'paid'}Paid plan{:else}Free plan{/if}{#if p.plan.ends_at} · until {plainDate(p.plan.ends_at)}{/if}</p>
	{#if p.plan.grace_until}<div class="od-banner warn">Your plan ended. Paid features stay on until {plainDate(p.plan.grace_until)}. Request a plan to keep them.</div>{/if}
	<div style="display:grid;gap:14px;margin-top:12px">
		<Meter label="Invoices this month" used={u.invoices.used} limit={u.invoices.limit} />
		<Meter label="Quotations this month" used={u.quotes.used} limit={u.quotes.limit} />
		<Meter label="Product listings" used={u.listings.used} limit={u.listings.limit} />
		<Meter label="Team seats" used={u.seats.used} limit={u.seats.limit} />
	</div>
	{#if u.resets_on}<p class="od-note">Monthly counts start again on {plainDate(u.resets_on)}.</p>{/if}
</section>

{#if pending && request}
	<section class="card ac-card" style="margin-top:16px" aria-live="polite">
		<h2>Your request</h2>
		<p>You asked for <b>{request.plan_code}</b>. Status: <span class="od-chip w">{REQUEST_STATUS[request.status] ?? request.status}</span></p>
		{#if request.staff_note}<p>Note from Saudaro: <span dir="auto">{request.staff_note}</span></p>{/if}
		<p class="od-note">We email the bank details for the transfer. The plan turns on when we receive the money.</p>
		<button type="button" class="btn btn-o" disabled={cancel.busy} onclick={withdraw}>Withdraw request</button>
		{#if cancel.error}<p class="err" role="alert">{cancel.error}</p>{/if}
	</section>
{:else if request && request.status === 'rejected'}
	<div class="od-banner warn" style="margin-top:16px">Your last request was declined{request.staff_note ? `: ${request.staff_note}` : ''}.</div>
{/if}

<h2 style="margin:24px 0 12px;font-size:20px">Plans</h2>
<PlanCards plans={data.plans} current={p.plan.code} requested={pending?.plan_code ?? null} onrequest={ask} />

<ConfirmDialog bind:open={dlg} title="Request {want ?? ''} plan" text="We reply with bank details. You pay by transfer, and we switch the plan on after the money arrives. Nothing is charged on this site." confirm="Send request" busy={act.busy} error={act.error} requestId={act.requestId} onconfirm={send}>
	<Field label="Note for us" optional count={[noteText.length, 500]} error={act.fields.contact_note}>{#snippet children({ id })}<div class="inp ta"><textarea {id} bind:value={noteText} maxlength="500" rows="3" placeholder="Phone or a good time to reach you"></textarea></div>{/snippet}</Field>
</ConfirmDialog>
