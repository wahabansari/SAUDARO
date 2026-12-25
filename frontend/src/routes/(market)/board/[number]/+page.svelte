<script lang="ts">
	import { invalidateAll } from '$app/navigation';
	import { page } from '$app/state';
	import Meta from '$lib/ui/market/Meta.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import Button from '$lib/ui/Button.svelte';
	import FormField from '$lib/ui/rfq/FormField.svelte';
	import StatusChip from '$lib/ui/rfq/StatusChip.svelte';
	import Countdown from '$lib/ui/rfq/Countdown.svelte';
	import QuoteDialog from '$lib/ui/rfq/QuoteDialog.svelte';
	import { gate, toasts } from '$lib/market/state.svelte';
	import { call, describe, ApiFail, type FieldErrors } from '$lib/rfq/client';
	import { countryOf, fmtDate, fmtMoney, fmtQty } from '$lib/rfq/format';
	import type { Question } from '$lib/rfq/types';
	import FileText from 'phosphor-svelte/lib/FileText';

	let { data } = $props();
	const r = $derived(data.rfq);
	const open = $derived(r.status === 'open');
	let quoteOpen = $state(false);
	let question = $state('');
	let asking = $state(false);
	let qErrors = $state<FieldErrors>({});
	let mine = $state<Question[]>([]);
	$effect(() => {
		mine = data.questions;
	});
	const next = $derived(encodeURIComponent(page.url.pathname));

	async function ask(e: SubmitEvent) {
		e.preventDefault();
		if (asking || !r.id) return;
		qErrors = {};
		if (question.trim().length < 3) return void (qErrors = { question: 'Write at least 3 characters.' });
		asking = true;
		try {
			const q = await call<Question>('POST', `rfqs/${r.id}/questions`, { question: question.trim() });
			mine = [...mine, q];
			question = '';
			toasts.push('Question sent to the buyer');
		} catch (err) {
			if (err instanceof ApiFail && Object.keys(err.fields).length) qErrors = err.fields;
			else qErrors = { question: describe(err) };
		} finally {
			asking = false;
		}
	}
	async function openFile(id: string) {
		try {
			const res = await call<{ url: string }>('GET', `board/${r.number}/attachments/${id}/link`);
			window.open(res.url, '_blank', 'noopener,noreferrer'); // a fresh 60 second link at each click
		} catch (err) {
			toasts.push(describe(err));
		}
	}
	async function sent() {
		await invalidateAll();
	}
</script>

<Meta
	title={`${r.product_name} ${fmtQty(r.quantity, r.unit)} - RFQ ${r.number}`}
	description={`Request for quotation ${r.number}: ${r.product_name}, ${fmtQty(r.quantity, r.unit)}, delivery to ${countryOf(r.dest_country) || 'the buyer'}.`}
	noindex={!open}
/>

<div class="rq-page"><div class="wrap">
	<div class="ph">
	<nav class="crumb" aria-label="Breadcrumb"><a href="/">Home</a><span aria-hidden="true">›</span><a href="/board">RFQ board</a><span aria-hidden="true">›</span><b>{r.number}</b></nav>

	<div class="rq-head">
		<div>
			<div class="row g8"><StatusChip status={r.status} /><span class="muted sm mono">{r.number}</span></div>
			<h1 style="margin-top:8px">{r.product_name}</h1>
			<p>{#if r.category}{r.category.name} · {/if}{fmtQty(r.quantity, r.unit)}{#if r.dest_country} · to {countryOf(r.dest_country)}{/if}</p>
		</div>
		{#if open}<Countdown until={r.quotes_due_at} />{/if}
	</div>
	</div>

	<div class="rq-detail">
		<div class="col g16">
			<section class="card pad24" aria-labelledby="req">
				<h3 id="req">Request</h3>
				<dl class="kv" style="margin-top:14px">
					<dt>Quantity</dt><dd>{fmtQty(r.quantity, r.unit)}</dd>
					<dt>Destination</dt><dd>{countryOf(r.dest_country)}{r.dest_port ? `, ${r.dest_port}` : ''}</dd>
					<dt>Incoterm</dt><dd>{r.incoterm ?? 'Not set'}</dd>
					<dt>Target price</dt><dd>{r.target_price ? fmtMoney(r.target_price, r.target_currency) : 'Not shared by the buyer'}</dd>
					<dt>Quotes so far</dt><dd>{r.quote_count >= 5 ? '5+' : r.quote_count}</dd>
					<dt>Closes</dt><dd>{fmtDate(r.quotes_due_at)}</dd>
					{#if r.full}
						<dt>Needed by</dt><dd>{r.delivery_by ? fmtDate(r.delivery_by) : 'Not set'}</dd>
						<dt>Payment terms</dt><dd>{r.payment_terms ?? 'Not set'}</dd>
						<dt>Samples</dt><dd>{r.sample_pref === 'free' ? 'Free samples preferred' : r.sample_pref === 'paid_ok' ? 'Paid samples are fine' : 'Not needed'}</dd>
						{#if r.hs_code}<dt>HS code</dt><dd>{r.hs_code}</dd>{/if}
						{#if r.packaging?.length}<dt>Packaging</dt><dd>{r.packaging.join(', ')}</dd>{/if}
					{/if}
				</dl>
				{#if r.specs}
					<hr class="hr" style="margin:18px 0" />
					<h3 style="font-size:14px">Specifications</h3>
					<p style="white-space:pre-wrap;margin-top:6px">{r.specs}</p>
				{/if}
			</section>

			<section class="card pad24" aria-labelledby="buyer">
				<h3 id="buyer">Buyer</h3>
				{#if r.buyer_name}
					<p style="margin-top:8px"><b>{r.buyer_name}</b></p>
				{:else}
					<p class="muted" style="margin-top:8px">Buyer contact details stay hidden until you quote.</p>
				{/if}
				{#if r.attachments?.length}
					<ul class="rq-files" style="margin-top:14px">
						{#each r.attachments as a (a.id)}
							<li><FileText size={18} weight="duotone" aria-hidden="true" /><span class="name">{a.name ?? 'File'}</span><span class="muted xs">{Math.max(1, Math.round(a.size_bytes / 1024))} KB</span><button type="button" class="btn btn-o btn-sm" onclick={() => openFile(a.id)}>Open</button></li>
						{/each}
					</ul>
				{/if}
			</section>

			{#if r.full && r.id}
				<section class="card pad24" aria-labelledby="qa">
					<h3 id="qa">Ask the buyer</h3>
					<p class="muted sm" style="margin-top:4px">Public answers are shown to every store that quotes.</p>
					{#if mine.length}
						<div class="col g12" style="margin-top:14px">
							{#each mine as q (q.id)}
								<div><b class="sm">{q.question}</b><p class="muted" style="margin-top:2px">{q.answer ?? 'Waiting for the buyer to answer.'}</p></div>
							{/each}
						</div>
					{/if}
					{#if open}
						<form onsubmit={ask} class="col g8" style="margin-top:16px" novalidate>
							<FormField label="Your question" error={qErrors.question} count={[question.length, 500]}>
								{#snippet children({ id, describedby, invalid })}
									<div class="inp ta" class:bad={invalid}><textarea {id} rows="3" bind:value={question} maxlength="520" aria-describedby={describedby}></textarea></div>
								{/snippet}
							</FormField>
							<div><Button type="submit" size="sm" loading={asking}>Send question</Button></div>
						</form>
					{/if}
				</section>
			{/if}
		</div>

		<aside class="rq-side" aria-label="Send a quotation">
			<div class="card pad24 col g12">
				{#if !open}
					<h3>This RFQ is closed</h3>
					<p class="muted">It no longer takes quotations.</p>
				{:else if !data.signedIn}
					<h3>Quote this RFQ</h3>
					<p class="muted">Sign in with a store account to send a quotation.</p>
					<a class="btn btn-p w100" href="/login?next={next}" onclick={(e) => { e.preventDefault(); gate.show('to send a quotation'); }}>Sign in to quote</a>
				{:else if !data.hasStore}
					<h3>Create your store to quote</h3>
					<p class="muted">Only published stores can send quotations.</p>
					<a class="btn btn-p w100" href="/sell/store">Set up your store</a>
				{:else if r.my_quote_id}
					<h3>You quoted this RFQ</h3>
					<p class="muted">You can revise your price and terms until the RFQ closes.</p>
					<Button full onclick={() => (quoteOpen = true)}>Edit your quote</Button>
					{#if r.my_thread_id}<a class="btn btn-o w100" href="/chats/{r.my_thread_id}">Open chat with the buyer</a>{/if}
				{:else if r.full}
					<h3>Send a quotation</h3>
					<p class="muted">Your price, quantity and terms go to the buyer. You can revise them later.</p>
					<Button full onclick={() => (quoteOpen = true)}>Send quote</Button>
				{:else}
					<h3>Limited RFQ</h3>
					<Alert variant="info">This RFQ is limited to other stores.</Alert>
				{/if}
			</div>
			<p class="muted xs">Keep payments and documents on Saudaro. Contact details are shared after a deal.</p>
		</aside>
	</div>
</div></div>

{#if r.full && r.id && open}
	<QuoteDialog
		bind:open={quoteOpen}
		rfq={{ id: r.id, number: r.number, product_name: r.product_name, quantity: r.quantity, unit: r.unit, incoterm: r.incoterm, payment_terms: r.payment_terms, dest_port: r.dest_port, target_currency: r.target_currency }}
		revising={r.my_quote_id}
		onsent={sent}
	/>
{/if}
