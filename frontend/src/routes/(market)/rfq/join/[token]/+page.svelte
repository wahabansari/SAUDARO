<script lang="ts">
	import { invalidateAll } from '$app/navigation';
	import { page } from '$app/state';
	import Meta from '$lib/ui/market/Meta.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import Button from '$lib/ui/Button.svelte';
	import Countdown from '$lib/ui/rfq/Countdown.svelte';
	import QuoteDialog from '$lib/ui/rfq/QuoteDialog.svelte';
	import { countryOf, fmtDate, fmtMoney, fmtQty } from '$lib/rfq/format';
	import LinkBreak from 'phosphor-svelte/lib/LinkBreak';

	let { data } = $props();
	let quoteOpen = $state(false);
	const next = $derived(encodeURIComponent(page.url.pathname));
</script>

<Meta title="Private RFQ" description="A private request for quotation." noindex />

<div class="rq-page"><div class="wrap" style="max-width:760px">
	{#if data.invalid}
		<div class="card rq-empty" style="margin-top:32px"><LinkBreak size={36} weight="duotone" aria-hidden="true" /><h2>This link is not valid</h2><p>It may have been replaced by a newer one, or the RFQ is closed. Ask the buyer for a new link.</p><a class="btn btn-o" href="/board">Browse the RFQ board</a></div>
	{:else}
		{@const r = data.rfq}
		<div class="rq-head" style="margin-top:24px"><div><span class="tag b">Private RFQ</span><h1 style="margin-top:8px">{r.product_name}</h1><p>{fmtQty(r.quantity, r.unit)}{#if r.dest_country} · to {countryOf(r.dest_country)}{/if}</p></div><Countdown until={r.quotes_due_at} /></div>
		<section class="card pad24">
			<dl class="kv">
				<dt>RFQ</dt><dd class="mono">{r.number}</dd>
				<dt>Incoterm</dt><dd>{r.incoterm ?? 'Not set'}</dd>
				<dt>Target price</dt><dd>{r.target_price ? fmtMoney(r.target_price, r.target_currency) : 'Not shared'}</dd>
				<dt>Closes</dt><dd>{fmtDate(r.quotes_due_at)}</dd>
				{#if r.full}<dt>Payment terms</dt><dd>{r.payment_terms ?? 'Not set'}</dd>{/if}
			</dl>
			{#if r.specs}<hr class="hr" style="margin:16px 0" /><p style="white-space:pre-wrap">{r.specs}</p>{/if}
		</section>
		<div class="card pad24 col g12" style="margin-top:16px">
			{#if !data.signedIn}
				<h3>Sign in to quote</h3>
				<p class="muted">This buyer shared the request only with you. Sign in with your store account to send a quotation.</p>
				<a class="btn btn-p" href="/login?next={next}">Sign in</a>
			{:else if r.full && r.id}
				<h3>{r.my_quote_id ? 'You quoted this RFQ' : 'Send a quotation'}</h3>
				<p class="muted">Your price and terms go only to this buyer.</p>
				<div><Button onclick={() => (quoteOpen = true)}>{r.my_quote_id ? 'Edit your quote' : 'Send quote'}</Button></div>
			{:else}
				<Alert variant="info">Sign in with a published store to quote.</Alert>
			{/if}
		</div>
		{#if r.full && r.id}
			<QuoteDialog bind:open={quoteOpen} rfq={{ id: r.id, number: r.number, product_name: r.product_name, quantity: r.quantity, unit: r.unit, incoterm: r.incoterm, payment_terms: r.payment_terms, dest_port: r.dest_port, target_currency: r.target_currency }} revising={r.my_quote_id} link={data.token} onsent={() => invalidateAll()} />
		{/if}
	{/if}
</div></div>
