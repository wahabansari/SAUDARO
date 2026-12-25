<script lang="ts">
	import { invalidateAll } from '$app/navigation';
	import { onMount } from 'svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	import Button from '$lib/ui/Button.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import Field from '$lib/ui/rfq/FormField.svelte';
	import StatusChip from '$lib/ui/orders/StatusChip.svelte';
	import ConfirmDialog from '$lib/ui/orders/ConfirmDialog.svelte';
	import FileDrop from '$lib/ui/orders/FileDrop.svelte';
	import { live } from '$lib/chat/live.svelte';
	import { Act, openLink } from '$lib/orders/act.svelte';
	import { DISPUTE_KINDS, OUTCOMES, dateTime, eventText, formatMoney, longDate } from '$lib/orders/format';

	let { data } = $props();
	const d = $derived(data.d);
	const admin = $derived(data.role === 'owner' || data.role === 'admin');
	const raiser = $derived(d.my_side === d.raised_by);
	const live_ = $derived(!['resolved', 'withdrawn', 'draft'].includes(d.status));
	const prop = $derived(d.proposal && !d.proposal.superseded ? d.proposal : null);
	const mine = $derived(prop ? (d.my_side === 'buyer' ? prop.buyer_decision : prop.seller_decision) : null);

	const act = new Act();
	const evAct = new Act();
	let reply = $state('');
	let replyErr = $state('');
	let token = $state<string | null>(null);
	let tname = $state<string | null>(null);
	let sure = $state<'review' | 'withdraw' | 'accept' | 'reject' | 'agree' | null>(null);
	let sureOpen = $state(false);
	let linkError = $state<string | null>(null);

	const COPY: Record<string, [string, string, string]> = {
		review: ['Ask Saudaro staff to review?', 'Staff will read the thread and the evidence and may suggest an outcome.', 'Request review'],
		withdraw: ['Withdraw this report?', 'The report closes and the payment hold is lifted.', 'Withdraw'],
		agree: ['Close as agreed?', 'Both sides solved this. The report closes and the payment hold is lifted.', 'We agreed'],
		accept: ['Accept the proposal?', 'If both sides accept, the report is resolved with this outcome.', 'Accept'],
		reject: ['Reject the proposal?', 'Staff will look at it again. They can revise a proposal once.', 'Reject']
	};
	function ask(k: NonNullable<typeof sure>) {
		act.reset();
		sure = k;
		sureOpen = true;
	}
	async function confirm() {
		if (!sure) return;
		const path = { review: 'request-review', withdraw: 'withdraw', agree: 'agree', accept: 'proposal/decision', reject: 'proposal/decision' }[sure];
		const body = sure === 'accept' ? { decision: 'accept' } : sure === 'reject' ? { decision: 'reject' } : undefined;
		if (await act.run('POST', `disputes/${d.id}/${path}`, body, 'Done')) sureOpen = false;
	}
	async function sendReply() {
		replyErr = '';
		if (reply.trim().length < 20) return void (replyErr = 'Write at least 20 characters.');
		if (await act.run('POST', `disputes/${d.id}/reply`, { text: reply.trim() }, 'Reply sent')) reply = '';
	}
	async function addEvidence() {
		if (token && (await evAct.run('POST', `disputes/${d.id}/evidence`, { file_token: token, kind: 'document' }, 'Evidence added'))) token = tname = null;
	}
	async function view(id: string) {
		linkError = await openLink(`disputes/${d.id}/evidence/${id}/link`);
	}
	let wait: ReturnType<typeof setTimeout> | undefined;
	onMount(() =>
		live.on((e) => {
			if (!['dispute.updated', 'resync'].includes(e.name)) return;
			clearTimeout(wait);
			wait = setTimeout(() => void invalidateAll(), 400);
		})
	);
</script>

<Meta title="{d.number} · Problem reports" description="A problem report." noindex />

<div class="rq-page od-page"><div class="wrap">
	<div class="ph">
	<nav class="crumb" aria-label="Breadcrumb"><a href="/disputes">Problem reports</a><span aria-hidden="true">›</span><b>{d.number}</b></nav>
	<div class="od-head">
		<div><h1>{d.number} <StatusChip kind="dispute" status={d.status} /></h1><p>{DISPUTE_KINDS[d.kind] ?? d.kind} · Order <a href="/orders/{d.order_id}">{d.order_number}</a> · {d.my_side === d.raised_by ? 'You reported it' : 'Reported against you'}</p></div>
	</div>
	</div>

	{#if d.status === 'resolved'}
		<div class="od-banner od-card ok" style="margin-bottom:16px"><span><b>Resolved{d.resolution ? `: ${d.resolution.replace(/_/g, ' ')}` : ''}.</b> {d.resolved_at ? longDate(d.resolved_at) : ''}</span><a href="/orders/{d.order_id}">See the order and any refund</a></div>
	{:else if live_ && d.response_due_at && d.status === 'open'}
		<div class="od-banner warn" style="margin-bottom:16px"><span><b>{raiser ? 'Waiting for the other side.' : 'A reply is needed.'}</b> They reply by {longDate(d.response_due_at)}. The next payment step is on hold.</span></div>
	{/if}

	<div class="od-grid">
		<div class="od-main">
			<section class="card od-card"><h2>What happened</h2><p style="white-space:pre-wrap;overflow-wrap:anywhere">{d.description}</p>
				<dl class="od-facts"><div><dt>Wants</dt><dd>{OUTCOMES[d.preferred_outcome] ?? d.preferred_outcome}</dd></div>{#if d.amount_affected}<div><dt>Amount affected</dt><dd class="od-num">{formatMoney(d.amount_affected, d.currency)}</dd></div>{/if}</dl>
				{#if d.reply_text}<div class="od-card tint"><h3>The reply</h3><p style="white-space:pre-wrap;overflow-wrap:anywhere">{d.reply_text}</p>{#if d.replied_at}<small class="od-note">{dateTime(d.replied_at)}</small>{/if}</div>{/if}
			</section>

			{#if prop}
				<section class="card od-card warm" aria-label="Staff proposal"><h2>Staff proposal</h2>
					<p><b>{OUTCOMES[prop.outcome] ?? prop.outcome}</b>{prop.amount ? `, ${formatMoney(prop.amount, prop.currency)}` : ''}</p>
					<p style="white-space:pre-wrap;overflow-wrap:anywhere">{prop.reason}</p>
					{#if prop.decide_by}<p class="od-note">Answer by {longDate(prop.decide_by)}.</p>{/if}
					{#if d.status === 'proposed' && admin && !mine}<div class="od-actions"><Button onclick={() => ask('accept')}>Accept</Button><Button variant="outline" onclick={() => ask('reject')}>Reject</Button></div>
					{:else if mine}<p>You {mine}. {mine === 'accepted' ? 'Waiting for the other side.' : ''}</p>{/if}
				</section>
			{/if}

			{#if d.can_reply && admin && live_}
				<section class="card od-card"><h2>Reply</h2>
					{#if act.error}<Alert variant="error">{act.error}</Alert>{/if}
					<Field label="Your reply" error={replyErr || act.fields.text} count={[reply.trim().length, 3000]}>{#snippet children({ id, invalid })}<div class="inp ta" class:bad={invalid}><textarea {id} rows="5" maxlength="3000" bind:value={reply}></textarea></div>{/snippet}</Field>
					<div><Button onclick={() => void sendReply()} loading={act.busy}>Send reply</Button></div>
				</section>
			{/if}

			<section class="card od-card"><h2>Evidence</h2>
				{#if linkError}<Alert variant="error">{linkError}</Alert>{/if}
				<ul class="rq-files">{#each d.evidence as e (e.id)}<li><button type="button" class="linkbtn name" onclick={() => void view(e.id)}>{e.kind === 'thread_snapshot' ? 'Saved deal thread' : e.name}</button><span class="od-note">{e.side === 'system' ? 'Saudaro' : e.side}</span></li>{/each}</ul>
				{#if live_ && admin}
					{#if evAct.error}<Alert variant="error">{evAct.error}</Alert>{/if}
					<FileDrop purpose="evidence" label="Add evidence" accept=".pdf,.jpg,.jpeg,.png,.docx,.xlsx" bind:token bind:name={tname} onchange={() => void addEvidence()} />
				{/if}
			</section>
		</div>
		<aside class="od-side">
			{#if live_ && admin}
				<section class="card od-card"><h3>Actions</h3>
					<div class="col g8">
						{#if ['open', 'responded'].includes(d.status)}<Button variant="outline" onclick={() => ask('review')}>Ask staff to review</Button>{/if}
						{#if raiser}<Button variant="outline" onclick={() => ask('agree')}>We agreed between us</Button><Button variant="outline" onclick={() => ask('withdraw')}>Withdraw</Button>{/if}
					</div></section>
			{/if}
			<section class="card od-card"><h3>Timeline</h3>
				<ol class="od-time">{#each [...d.events].reverse() as e (e.id)}<li>{eventText(e.kind)}{#if e.text}<small>{e.text}</small>{/if}<small>{dateTime(e.at)} · {e.actor_side === 'staff' ? 'Saudaro staff' : (e.actor_side ?? 'System')}</small></li>{/each}</ol></section>
			<section class="card od-card tint"><p class="od-note">{d.note}</p></section>
		</aside>
	</div>
</div></div>

<ConfirmDialog bind:open={sureOpen} title={sure ? COPY[sure][0] : ''} text={sure ? COPY[sure][1] : ''} confirm={sure ? COPY[sure][2] : 'OK'} busy={act.busy} error={act.error} requestId={act.requestId} onconfirm={() => void confirm()} />
