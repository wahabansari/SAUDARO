<script lang="ts">
	import Disclosure from '$lib/ui/Disclosure.svelte';
	import { invalidateAll } from '$app/navigation';
	import { onMount } from 'svelte';
	import Lock from 'phosphor-svelte/lib/Lock';
	import CaretDown from 'phosphor-svelte/lib/CaretDown';
	import Meta from '$lib/ui/market/Meta.svelte';
	import Button from '$lib/ui/Button.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import OrderHeader from '$lib/ui/orders/OrderHeader.svelte';
	import StatusChip from '$lib/ui/orders/StatusChip.svelte';
	import BankCard from '$lib/ui/orders/BankCard.svelte';
	import BankForm, { type BankInput } from '$lib/ui/orders/BankForm.svelte';
	import ProofForm from '$lib/ui/orders/ProofForm.svelte';
	import DecisionDialog from '$lib/ui/orders/DecisionDialog.svelte';
	import RefundCard from '$lib/ui/orders/RefundCard.svelte';
	import ReauthDialog from '$lib/ui/orders/ReauthDialog.svelte';
	import ConfirmDialog from '$lib/ui/orders/ConfirmDialog.svelte';
	import Field from '$lib/ui/rfq/FormField.svelte';
	import { live } from '$lib/chat/live.svelte';
	import { Act, openLink } from '$lib/orders/act.svelte';
	import { reauth } from '$lib/orders/reauth.svelte';
	import { PROOF_STATUS, TERMS, UNLOCK, cleanAmount, dueText, formatMoney, longDate } from '$lib/orders/format';
	import { toasts } from '$lib/market/state.svelte';
	import type { ProofT, StepT } from '$lib/orders/types';

	let { data } = $props();
	const pay = $derived(data.pay);
	const o = $derived(data.d.order);
	const seller = $derived(pay.my_side === 'seller');
	const admin = $derived(data.role === 'owner' || data.role === 'admin');
	const write = $derived(admin || data.role === 'sales');
	const lc = $derived(pay.payment_method === 'lc');
	const clock = $derived(new Date(data.d.server_time).getTime());
	const ins = $derived(pay.instructions);
	const OPEN = ['due', 'partial', 'proof_sent', 'on_hold', 'lc_opened'];
	const firstOpen = $derived(pay.steps.find((s) => OPEN.includes(s.status))?.id ?? pay.steps[0]?.id ?? null);
	let picked = $state<string | null>(null);
	const openId = $derived(picked ?? (pay.steps.some((s) => s.id === data.step) ? data.step : firstOpen));
	let tip = $state<string | null>(null);
	let linkError = $state<string | null>(null);

	// seller: share details
	const share = new Act();
	const ack = new Act();
	const withdraw = new Act();
	const lcAct = new Act();
	let mode = $state<'template' | 'form'>('form');
	let form = $state<BankInput>({ holder: '', bank: '', account: '', swift: '', currency: 'USD', country: '' });
	let editing = $state(false);
	let warn = $state(false);
	let phoneOk = $state(false);
	let dec = $state<{ step: StepT; proof: ProofT } | null>(null);
	let decOpen = $state(false);
	let choice = $state<'received' | 'different_amount' | 'not_received'>('received');
	let lcOpen = $state(false);
	let lcAmount = $state('');
	const template = $derived(data.template && data.template.storage_mode === 'template' && data.template.details ? data.template : null);
	$effect.pre(() => {
		if (template && !editing) mode = 'template';
	});

	async function send(): Promise<void> {
		const body = mode === 'template' ? { use_template: true } : { use_template: false, details: { ...form, account: form.account.trim() } };
		const ok = await share.run('POST', `orders/${o.id}/payment-instructions`, body, 'Payment details shared');
		if (ok) [editing, warn] = [false, false];
		else if (share.code === 'REAUTH_REQUIRED') reauth.ask(send);
	}
	function review() {
		share.reset();
		if (ins.shared && !warn) warn = true;
		else void send();
	}
	async function acknowledge() {
		await ack.run('POST', `orders/${o.id}/payment-instructions/ack`, undefined, 'Thank you');
	}
	async function unproof(p: ProofT) {
		await withdraw.run('DELETE', `payment-proofs/${p.id}`, undefined, 'Proof withdrawn');
	}
	async function lcPaid(s: StepT) {
		const a = cleanAmount(lcAmount, s.currency);
		if (!a) return void (lcAct.error = 'Enter the amount received.');
		if (await lcAct.run('POST', `payment-steps/${s.id}/lc-paid`, { received_amount: a }, 'Payment recorded')) lcOpen = false;
	}
	async function receipt(p: ProofT) {
		linkError = await openLink(`payment-proofs/${p.id}/link`);
	}
	function decide(s: StepT, p: ProofT, c: typeof choice) {
		dec = { step: s, proof: p };
		choice = c;
		decOpen = true;
	}
	const pendingProof = (s: StepT) => s.proofs.find((p) => p.status === 'pending') ?? null;
	const stage = (s: StepT): number => (!ins.shared ? 0 : s.status === 'proof_sent' ? 3 : s.status === 'confirmed' ? 4 : 1);

	let wait: ReturnType<typeof setTimeout> | undefined;
	onMount(() =>
		live.on((e) => {
			if (!['payment.updated', 'order.updated', 'dispute.updated', 'resync'].includes(e.name)) return;
			if (e.data.order_id && e.data.order_id !== o.id) return;
			if (e.name === 'payment.updated' && decOpen) {
				decOpen = false;
				toasts.push('This payment changed. We refreshed it.');
			}
			clearTimeout(wait);
			wait = setTimeout(() => void invalidateAll(), 400);
		})
	);
</script>

<Meta title="Payments · {o.number}" description="Payment plan and proof." noindex />

<div class="rq-page od-page"><div class="wrap">
	<OrderHeader order={o} tab="payments" role={data.role} />
	<div class="od-grid">
		<div class="od-main">
			<section class="card od-card" aria-label="Payment plan">
				<div class="row" style="justify-content:space-between;flex-wrap:wrap"><h2>{o.payment_terms_text ?? TERMS[pay.payment_terms] ?? pay.payment_terms}</h2>{#if pay.payment_on_hold}<StatusChip kind="step" status="on_hold" />{/if}</div>
				<dl class="od-facts">
					<div><dt>Order value</dt><dd class="od-num">{formatMoney(pay.summary.total, pay.summary.currency)}</dd></div>
					<div><dt>Confirmed so far</dt><dd class="od-num">{formatMoney(pay.summary.confirmed, pay.summary.currency)}</dd></div>
				</dl>
				{#if pay.payment_on_hold}<div class="od-banner bad"><span><b>On hold: a problem report is open.</b> Payment steps are paused on both sides.</span><a href="/disputes?order={o.id}">See the report</a></div>{/if}
				{#if ins.shared && ins.needs_ack && !seller}
					<div class="od-banner warn" role="alert">
						<span><b>Payment details changed.</b> Saudaro never changes bank details by message. Confirm the change by phone with the seller before you pay.</span>
						<label class="row g8"><input type="checkbox" bind:checked={phoneOk} /> I confirmed the change by phone</label>
						{#if phoneOk}<Button onclick={() => void acknowledge()} loading={ack.busy}>Show the new details</Button>{/if}
					</div>
				{:else if ins.shared && ins.changed_recently && seller}
					<div class="od-banner warn"><span>You changed the payment details in the last 48 hours. The buyer must confirm the change by phone before they see the new details.</span></div>
				{/if}
				{#if linkError}<Alert variant="error">{linkError}</Alert>{/if}

				<ol class="od-plan">
					{#each pay.steps as s (s.id)}
						{@const isOpen = openId === s.id}
						{@const p = pendingProof(s)}
						{@const due = dueText(s.due_at, clock)}
						<li class="od-step" class:open={isOpen} class:locked={s.status === 'locked'}>
							<button type="button" aria-expanded={isOpen} aria-controls="st-{s.id}" onclick={() => { if (s.status === 'locked') tip = tip === s.id ? null : s.id; else picked = isOpen ? '' : s.id; }}>
								<span><b>{s.label}</b><small class="od-note" style="display:block">{s.percent}% · {s.status === 'confirmed' ? `Confirmed ${formatMoney(s.confirmed_amount, s.currency)}` : s.status === 'locked' ? UNLOCK[s.trigger] : due.text}{#if s.overdue}<span class="bad"> · Overdue</span>{/if}</small></span>
								<span class="amt od-num"><b>{formatMoney(s.amount, s.currency)}</b></span>
								<span class="row g8"><StatusChip kind="step" status={s.status} />{#if s.status === 'locked'}<Lock size={16} aria-hidden="true" weight="duotone" />{:else}<CaretDown size={16} aria-hidden="true" />{/if}</span>
							</button>
							{#if tip === s.id}<p class="od-note" role="status" style="padding:0 16px 12px">{UNLOCK[s.trigger]}</p>{/if}
							{#if isOpen && s.status !== 'locked'}
								<div class="body" id="st-{s.id}">
									{#if s.status === 'cancelled'}<p>Order cancelled.</p>
									{:else if s.status === 'on_hold'}<p><b>On hold: a problem is open.</b> <a href="/disputes?order={o.id}">See the report</a></p>
									{:else if s.status === 'confirmed'}<p>Confirmed {formatMoney(s.confirmed_amount, s.currency)}.</p>
									{:else}
										<ol class="od-pay" aria-label="Payment steps">
											{#each ['Details shared', 'Pay from your bank', 'Send proof', 'Seller confirms'] as t, i (t)}<li class:done={i < stage(s)} class:on={i === stage(s)}>{t}</li>{/each}
										</ol>

										{#if !ins.shared}
											{#if seller}
												{#if admin}
													<h3>Share payment details for this order</h3>
													{#if share.error}<Alert variant="error">{share.error}{#if share.requestId}<br /><small class="od-mono">{share.requestId}</small>{/if}</Alert>{/if}
													{#if template}
														<fieldset class="od-choice"><legend>Where do the details come from?</legend>
															<label><input type="radio" bind:group={mode} value="template" /><span>Use my saved template<small>{template.details?.bank}, {template.details?.account}</small></span></label>
															<label><input type="radio" bind:group={mode} value="form" /><span>Fill the form for this order</span></label>
														</fieldset>
													{/if}
													{#if mode === 'form'}<BankForm bind:form errors={share.fields} />{/if}
													<div><Button onclick={review} loading={share.busy}>Share payment details</Button></div>
												{:else}<p>Waiting for an owner or admin to share the payment details.</p>{/if}
											{:else}
												<p><b>Waiting for the seller to share payment details.</b></p>
												{#if o.thread_id}<a class="btn btn-o" href="/chats/{o.thread_id}">Ask the seller</a>{/if}
											{/if}
										{:else if seller}
											{#if ins.details}<h3>What the buyer sees</h3><BankCard details={ins.details} orderId={o.id} reference={ins.reference} canCopy={false} />{/if}
											{#if p}
												<div class="card od-card tint">
													<h3>The buyer sent proof</h3>
													<dl class="od-facts"><div><dt>Amount</dt><dd class="od-num">{formatMoney(p.amount, p.currency)}</dd></div><div><dt>Date</dt><dd>{longDate(p.paid_on)}</dd></div>{#if p.bank_reference}<div><dt>Reference</dt><dd class="od-mono">{p.bank_reference}</dd></div>{/if}</dl>
													<div class="od-actions"><Button variant="outline" onclick={() => void receipt(p)}>Open the receipt</Button></div>
													{#if admin && !pay.payment_on_hold}
														<div class="od-actions">
															<Button onclick={() => decide(s, p, 'received')}>{lc ? 'Confirm L/C opened' : 'Money received'}</Button>
															{#if !lc}<Button variant="outline" onclick={() => decide(s, p, 'different_amount')}>Different amount</Button><Button variant="outline" onclick={() => decide(s, p, 'not_received')}>Not received</Button>{/if}
														</div>
													{:else if !admin}<p class="od-note">Only an owner or admin can confirm a payment.</p>{/if}
												</div>
											{:else if s.status === 'lc_opened' && admin}
												<div class="od-actions"><Button onclick={() => { lcAct.reset(); lcAmount = s.amount; lcOpen = true; }}>Confirm bank paid</Button></div>
											{:else}
												<p>Waiting for the buyer{s.status === 'partial' ? ` to pay the rest. Confirmed so far: ${formatMoney(s.confirmed_amount, s.currency)}` : ' to pay'}.</p>
											{/if}
											{#if admin && s.status !== 'proof_sent'}<div><Button variant="outline" onclick={() => { editing = true; mode = 'form'; share.reset(); }}>Update details for this order</Button></div>{/if}
											{#if editing}
												<div class="card od-card"><h3>Update the details for this order</h3><BankForm bind:form errors={share.fields} />
													<div class="od-actions"><Button onclick={review} loading={share.busy}>Save new details</Button><Button variant="outline" onclick={() => (editing = false)}>Cancel</Button></div></div>
											{/if}
										{:else}
											<!-- buyer -->
											{#if s.status === 'proof_sent' && p}
												<div class="card od-card tint"><h3>Proof sent</h3><p>Waiting for the seller. The seller usually confirms in 1 day.</p>
													<dl class="od-facts"><div><dt>Amount</dt><dd class="od-num">{formatMoney(p.amount, p.currency)}</dd></div><div><dt>Paid on</dt><dd>{longDate(p.paid_on)}</dd></div></dl>
													<div class="od-actions"><Button variant="outline" onclick={() => void receipt(p)}>Open the receipt</Button>{#if write}<Button variant="outline" onclick={() => void unproof(p)} loading={withdraw.busy}>Withdraw proof</Button>{/if}</div>
													{#if withdraw.error}<p class="err">{withdraw.error}</p>{/if}
												</div>
											{:else if s.status === 'lc_opened'}<p><b>L/C opened.</b> The seller confirms when the bank pays against documents.</p>
											{:else if ins.needs_ack}<p>The payment details changed. Confirm the change by phone to see them.</p>
											{:else}
												{#if s.status === 'partial'}<p>Confirmed so far: <b class="od-num">{formatMoney(s.confirmed_amount, s.currency)}</b> of <b class="od-num">{formatMoney(s.amount, s.currency)}</b>. Send proof for the rest.</p>{/if}
												{#if !lc}<h3>1. Pay to this account</h3>{#if ins.details}<BankCard details={ins.details} orderId={o.id} reference={ins.reference} canCopy={admin} />{/if}{/if}
												{#if write}
													<h3>{lc ? 'Open the letter of credit' : '2. Send your proof'}</h3>
													{#each s.proofs.filter((x) => x.status === 'not_received') as r (r.id)}<Alert variant="warning">The seller did not receive your last payment{r.seller_note ? `: ${r.seller_note}` : ''}. Check with your bank and send new proof.</Alert>{/each}
													<ProofForm step={s} orderCurrency={o.currency} orderDate={o.created_at.slice(0, 10)} {lc} />
												{:else}<p class="od-note">Ask an admin to send the proof.</p>{/if}
												{#if o.thread_id}<a href="/chats/{o.thread_id}">Ask the seller a question</a>{/if}
											{/if}
										{/if}
									{/if}
									{#if s.proofs.length}
										<Disclosure>{#snippet head()}Proof history ({s.proofs.length}){/snippet}
											<ul class="od-act" style="margin-top:8px">{#each s.proofs as x (x.id)}<li><span class="pt"></span><span><span class="od-num">{formatMoney(x.amount, x.currency)}</span> · {PROOF_STATUS[x.status] ?? x.status}{#if x.received_amount} ({formatMoney(x.received_amount, x.currency)} received){/if}<small>{longDate(x.paid_on)}{x.seller_note ? ` · ${x.seller_note}` : ''}</small></span></li>{/each}</ul>
										</Disclosure>
									{/if}
								</div>
							{/if}
						</li>
					{/each}
				</ol>
			</section>

			<RefundCard refunds={pay.refunds} side={pay.my_side} role={data.role} />

			<section class="card od-card"><h2>History</h2>
				{#if pay.activity.length}
					<table class="ac-tbl"><thead><tr><th>Date</th><th>Event</th><th>By</th></tr></thead><tbody>
						{#each pay.activity as e (e.id)}<tr><td>{longDate(e.at)}</td><td>{e.kind.replace(/^[a-z]+\./, '').replace(/_/g, ' ')}</td><td>{e.actor_side ?? 'System'}</td></tr>{/each}
					</tbody></table>
				{:else}<p class="od-note">No payment history yet.</p>{/if}
			</section>
		</div>

		<aside class="od-side">
			<section class="card od-card"><h2>Summary</h2>
				<div class="od-line"><span>Order value</span><b class="od-num">{formatMoney(pay.summary.total, pay.summary.currency)}</b></div>
				<div class="od-line"><span>Confirmed</span><b class="od-num">{formatMoney(pay.summary.confirmed, pay.summary.currency)}</b></div>
				<p class="od-note">Saudaro records payment status. Funds move through your bank.</p>
			</section>
			<section class="card od-card tint"><h3>Pay safely</h3>
				<ul class="plain"><li>Pay only to the account shown here.</li><li>The account name must match the verified company.</li><li>Never pay to a personal account.</li><li>Saudaro never changes bank details by message. Confirm changes by phone.</li></ul></section>
			<section class="card od-card"><h3>Something wrong?</h3><p class="od-note">If the goods or the payment are not as agreed, report a problem.</p>{#if admin && !['completed', 'cancelled'].includes(o.status)}<a class="btn btn-o" href="/orders/{o.id}/dispute/new">Report a problem</a>{/if}</section>
			{#if seller && admin}<section class="card od-card"><h3>Getting paid?</h3><p class="od-note">Save your payment details once and reuse them.</p><a class="btn btn-o" href="/account/payments">Payment details</a></section>{/if}
		</aside>
	</div>
</div></div>

{#if dec}<DecisionDialog bind:open={decOpen} step={dec.step} proof={dec.proof} bind:choice />{/if}
<ReauthDialog />
<ConfirmDialog bind:open={warn} title="Update the payment details" text="The buyer is warned for 48 hours and must confirm the change by phone before they see the new details. Saudaro never changes bank details by message." confirm="Share the new details" busy={share.busy} error={share.error} requestId={share.requestId} onconfirm={() => void send()} />
<ConfirmDialog bind:open={lcOpen} title="Confirm the bank paid" confirm="Confirm payment" busy={lcAct.busy} error={lcAct.error} onconfirm={() => { const s = pay.steps.find((x) => x.status === 'lc_opened'); if (s) void lcPaid(s); }}>
	<Field label="Amount received" error={lcAct.fields.received_amount}>{#snippet children({ id })}<div class="inp"><input {id} inputmode="decimal" autocomplete="off" bind:value={lcAmount} /></div>{/snippet}</Field>
</ConfirmDialog>
