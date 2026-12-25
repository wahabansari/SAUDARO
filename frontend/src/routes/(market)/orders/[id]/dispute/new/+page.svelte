<script lang="ts">
	import { goto } from '$app/navigation';
	import Meta from '$lib/ui/market/Meta.svelte';
	import Button from '$lib/ui/Button.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import Field from '$lib/ui/rfq/FormField.svelte';
	import ConfirmDialog from '$lib/ui/orders/ConfirmDialog.svelte';
	import FileDrop from '$lib/ui/orders/FileDrop.svelte';
	import { Act, openLink } from '$lib/orders/act.svelte';
	import { BUYER_KINDS, DISPUTE_KINDS, OUTCOMES, SELLER_KINDS, SELLER_OUTCOMES, cleanAmount, formatMoney } from '$lib/orders/format';
	import { toasts } from '$lib/market/state.svelte';
	import type { DisputeT } from '$lib/orders/types';

	let { data } = $props();
	const o = $derived(data.d.order);
	const seller = $derived(o.my_side === 'seller');
	const admin = $derived(data.role === 'owner' || data.role === 'admin');
	const kinds = $derived(seller ? SELLER_KINDS : BUYER_KINDS);
	const outcomes = $derived(seller ? SELLER_OUTCOMES : Object.keys(OUTCOMES));
	const STEPS = ['What happened', 'Evidence', 'What you want', 'Send'];
	const act = new Act();
	const sendAct = new Act();

	let step = $state(0);
	let kind = $state(data.draft?.kind ?? '');
	let description = $state(data.draft?.description ?? '');
	let outcome = $state(data.draft?.preferred_outcome ?? '');
	let amount = $state(data.draft?.amount_affected ?? '');
	let id = $state<string | null>(data.draft?.id ?? null);
	let files = $state<Array<{ id: string; name: string }>>((data.draft?.evidence ?? []).filter((e) => e.kind !== 'thread_snapshot').map((e) => ({ id: e.id, name: e.name })));
	let token = $state<string | null>(null);
	let tname = $state<string | null>(null);
	let local = $state<Record<string, string>>({});
	let confirm = $state(false);
	let heading = $state<HTMLElement>();
	let linkError = $state<string | null>(null);
	let dirty = $state(false);
	const errors = $derived<Record<string, string>>({ ...local, ...act.fields });

	function go(n: number) {
		step = n;
		void Promise.resolve().then(() => heading?.focus());
	}
	function check(n: number): boolean {
		local = {};
		if (n === 0) {
			if (!kind) local.kind = 'Choose what went wrong.';
			if (description.trim().length < 20) local.description = 'Describe what was agreed and what you got, in at least 20 characters.';
		}
		if (n === 2) {
			if (!outcome) local.preferred_outcome = 'Choose what you want.';
			if (['partial_refund', 'full_refund'].includes(outcome) && amount && (!cleanAmount(amount, o.currency) || Number(cleanAmount(amount, o.currency)) <= 0)) local.amount_affected = 'Enter an amount above 0.';
		}
		return !Object.keys(local).length;
	}
	/** The draft is made on the server when the user first needs a place for evidence. */
	async function save(): Promise<boolean> {
		const body = { kind, description: description.trim(), preferred_outcome: outcome || (seller ? 'more_time' : 'partial_refund'), amount_affected: amount ? cleanAmount(amount, o.currency) || null : null };
		if (id) return !!(await act.run('PATCH', `disputes/${id}`, body));
		const made = await act.run<DisputeT>('POST', `orders/${o.id}/disputes`, { ...body, send: false });
		if (made) id = made.id;
		return !!made;
	}
	async function next() {
		if (!check(step)) {
			document.querySelector<HTMLElement>('[data-bad]')?.focus();
			return;
		}
		if (step === 0 || step === 2) {
			if (step === 2 && !(await save())) return;
			if (step === 0 && !(await save())) return;
		}
		go(step + 1);
	}
	async function addFile() {
		if (!token || !id) return;
		if (files.length >= 20) return void (act.error = 'Up to 20 files.');
		const r = await act.run<{ id: string }>('POST', `disputes/${id}/evidence`, { file_token: token, kind: 'document' });
		if (r) {
			files = [...files, { id: r.id, name: tname ?? 'file' }];
			token = tname = null;
		}
	}
	async function remove(f: { id: string }) {
		if (await act.run('DELETE', `disputes/${id}/evidence/${f.id}`)) files = files.filter((x) => x.id !== f.id);
	}
	async function draftOnly() {
		if (!check(0) || !(await save())) return;
		toasts.push('Draft saved');
		void goto(`/orders/${o.id}`);
	}
	async function send() {
		if (!id) return;
		if (!(await save())) return void (confirm = false);
		const ok = await sendAct.run('POST', `disputes/${id}/send`, undefined);
		if (ok) {
			dirty = false;
			toasts.push('Problem report sent. The other side has 5 working days to reply.');
			void goto(`/disputes/${id}`);
		}
	}
	async function view(fid: string) {
		linkError = await openLink(`disputes/${id}/evidence/${fid}/link`);
	}
</script>

<Meta title="Report a problem · {o.number}" description="Report a problem with an order." noindex />

<svelte:window onbeforeunload={(e) => { if (dirty && step < 3) e.preventDefault(); }} />

<div class="rq-page od-page"><div class="wrap" style="max-width:1100px">
	<div class="ph">
	<nav class="crumb" aria-label="Breadcrumb"><a href="/orders">Orders</a><span aria-hidden="true">›</span><a href="/orders/{o.id}">{o.number}</a><span aria-hidden="true">›</span><b>Report a problem</b></nav>
	<div class="od-head"><div><h1>Report a problem</h1><p>{o.number} · {o.product_title}</p></div></div>
	</div>

	{#if !admin}
		<div class="card rq-empty"><h2>Ask an admin</h2><p>Only an owner or admin can report a problem.</p><a class="btn btn-o" href="/orders/{o.id}">Back to the order</a></div>
	{:else if data.existing}
		<div class="card rq-empty"><h2>A problem is already open</h2><p>This order already has a problem report. Continue there.</p><a class="btn btn-p" href="/disputes/{data.existing.id}">Open {data.existing.number}</a></div>
	{:else if ['completed'].includes(o.status)}
		<div class="card rq-empty"><h2>This order is completed</h2><p>A problem cannot be reported after the order is completed.</p><a class="btn btn-o" href="/orders/{o.id}">Back to the order</a></div>
	{:else}
		<div class="od-banner info" style="margin-bottom:16px"><span><b>Talk to the {seller ? 'buyer' : 'store'} first.</b> Many problems are solved in the chat.</span>{#if o.thread_id}<a href="/chats/{o.thread_id}">Open chat</a>{/if}</div>
		<div class="rq-wiz">
			<div>
				<ol class="rq-steps" aria-label="Steps">
					{#each STEPS as s, i (s)}<li class:on={i === step} class:done={i < step}><button type="button" disabled={i >= step} onclick={() => go(i)}><i>{i + 1}</i>{s}</button>{#if i < STEPS.length - 1}<span class="ln"></span>{/if}</li>{/each}
				</ol>
				<div class="rq-progress" role="progressbar" aria-label="Step {step + 1} of 4" aria-valuenow={step + 1} aria-valuemin="1" aria-valuemax="4"><i style="width:{(step + 1) * 25}%"></i></div>

				<form class="rq-step rq-in" onsubmit={(e) => { e.preventDefault(); if (step < 3) void next(); }} novalidate>
					<h2 tabindex="-1" bind:this={heading}>{STEPS[step]}</h2>
					<p class="sr" aria-live="polite">Step {step + 1} of 4</p>
					{#if act.error}<Alert variant="error">{act.error}{#if act.code === 'DISPUTE_EXISTS' || act.code === 'DISPUTE_NOT_ALLOWED'}{' '}<a href="/orders/{o.id}">Back to the order</a>{/if}</Alert>{/if}

					{#if step === 0}
						<fieldset class="od-choice" oninput={() => (dirty = true)}><legend>Type of problem</legend>
							{#each kinds as k (k)}<label><input type="radio" bind:group={kind} value={k} /><span>{DISPUTE_KINDS[k]}</span></label>{/each}
						</fieldset>
						{#if errors.kind}<p class="err" data-bad tabindex="-1">{errors.kind}</p>{/if}
						<Field label="What happened?" hint="Describe what was agreed and what you got" error={errors.description} count={[description.trim().length, 3000]}>
							{#snippet children({ id: fid, invalid })}<div class="inp ta" class:bad={invalid}><textarea id={fid} data-bad={invalid || undefined} rows="6" maxlength="3000" bind:value={description} oninput={() => (dirty = true)}></textarea></div>{/snippet}
						</Field>
					{:else if step === 1}
						<p class="od-note">Add photos, reports or documents. Messages from the deal thread are added for you.</p>
						{#if linkError}<Alert variant="error">{linkError}</Alert>{/if}
						{#if files.length}<ul class="rq-files">{#each files as f (f.id)}<li><button type="button" class="linkbtn name" onclick={() => void view(f.id)}>{f.name}</button><button type="button" class="linkbtn" aria-label="Remove {f.name}" onclick={() => void remove(f)}>Remove</button></li>{/each}</ul>{/if}
						{#if files.length < 20}
							<FileDrop purpose="evidence" label="Add evidence" accept=".pdf,.jpg,.jpeg,.png,.docx,.xlsx" maxMb={10} bind:token bind:name={tname} onchange={() => void addFile()} />
						{:else}<p class="od-note">Up to 20 files.</p>{/if}
					{:else if step === 2}
						<fieldset class="od-choice" oninput={() => (dirty = true)}><legend>What do you want?</legend>
							{#each outcomes as k (k)}<label><input type="radio" bind:group={outcome} value={k} /><span>{OUTCOMES[k]}</span></label>{/each}
						</fieldset>
						{#if errors.preferred_outcome}<p class="err" data-bad tabindex="-1">{errors.preferred_outcome}</p>{/if}
						{#if ['partial_refund', 'full_refund'].includes(outcome)}
							<Field label="Amount affected" optional hint="The order total is {formatMoney(o.total, o.currency)}" error={errors.amount_affected}>
								{#snippet children({ id: fid, invalid })}<div class="inp" class:bad={invalid}><input id={fid} inputmode="decimal" autocomplete="off" bind:value={amount} oninput={() => (dirty = true)} /><span class="sfx">{o.currency}</span></div>{/snippet}
							</Field>
						{/if}
					{:else}
						<dl class="od-facts" style="grid-template-columns:1fr">
							<div><dt>Order</dt><dd>{o.number}</dd></div>
							<div><dt>Problem</dt><dd>{DISPUTE_KINDS[kind] ?? kind}</dd></div>
							<div><dt>What happened</dt><dd style="font-weight:400;white-space:pre-wrap">{description}</dd></div>
							<div><dt>Evidence</dt><dd>{files.length} {files.length === 1 ? 'file' : 'files'} and the deal thread</dd></div>
							<div><dt>You want</dt><dd>{OUTCOMES[outcome] ?? outcome}{amount ? `, ${formatMoney(cleanAmount(amount, o.currency), o.currency)}` : ''}</dd></div>
						</dl>
					{/if}

					<div class="rq-actions">
						<span class="row g8">
							{#if step > 0}<Button variant="outline" onclick={() => go(step - 1)} disabled={act.busy}>Back</Button>{/if}
							{#if step < 3}<Button variant="text" onclick={() => void draftOnly()} disabled={act.busy}>Save as draft</Button>{/if}
						</span>
						{#if step < 3}<Button type="submit" loading={act.busy}>Next</Button>{:else}<Button onclick={() => { sendAct.reset(); confirm = true; }}>Send problem report</Button>{/if}
					</div>
				</form>
			</div>
			<aside class="rq-sum">
				<section class="card od-card tint"><h3>What happens next</h3>
					<ol class="plain" style="list-style:decimal;padding-left:18px"><li>The {seller ? 'buyer' : 'seller'} is told and has 5 working days to reply.</li><li>If it is not solved, Saudaro staff review the thread and the evidence.</li><li>Staff can suggest a fair outcome. Both sides accept or reject.</li></ol></section>
				<section class="card od-card"><h3>Before you send</h3><ul class="plain"><li>The next payment step is put on hold on both sides.</li><li>The deal thread is saved as it is now and cannot be changed.</li><li>A problem report does not replace legal remedies.</li></ul></section>
			</aside>
		</div>
	{/if}
</div></div>

<ConfirmDialog bind:open={confirm} title="Send this problem report?" text="The next payment step will be put on hold on both sides until it is resolved." confirm="Send problem report" busy={sendAct.busy || act.busy} error={sendAct.error ?? act.error} requestId={sendAct.requestId} onconfirm={() => void send()} />
