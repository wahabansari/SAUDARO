<script lang="ts">
	import Meta from '$lib/ui/market/Meta.svelte';
	import { formatMoney } from '$lib/orders/format';
	import { DOC_NAMES, plainDate } from '$lib/m5/format';
	import SealCheck from 'phosphor-svelte/lib/SealCheck';
	import WarningCircle from 'phosphor-svelte/lib/WarningCircle';
	let { data } = $props();
	const d = $derived(data.doc);
	const good = $derived(data.found && !!d && d.valid && d.status !== 'void');
</script>

<Meta title="Check an invoice" description="Check that an invoice was issued on Saudaro." noindex />
<div class="rq-page"><div class="wrap" style="max-width:560px">
	<div class="card od-card" role="status" style="align-items:flex-start;gap:12px">
		{#if !data.found || !d}
			<WarningCircle size={36} weight="duotone" aria-hidden="true" />
			<h1 style="font-size:22px">We cannot find this invoice</h1>
			<p>The code is not known. Ask the sender for the invoice again. Do not pay against a document that fails this check.</p>
		{:else}
			{#if good}<SealCheck size={36} weight="duotone" aria-hidden="true" />{:else}<WarningCircle size={36} weight="duotone" aria-hidden="true" />{/if}
			<h1 style="font-size:22px">{good ? 'This invoice is genuine' : d.status === 'void' ? 'This invoice was voided' : 'This invoice is not valid'}</h1>
			<dl class="od-facts" style="grid-template-columns:1fr 1fr;width:100%">
				<div><dt>Document</dt><dd>{DOC_NAMES[d.doc_type] ?? d.doc_type}</dd></div>
				<div><dt>Number</dt><dd>{d.number}</dd></div>
				<div><dt>Issued by</dt><dd dir="auto">{d.seller_name}</dd></div>
				<div><dt>Issued on</dt><dd>{plainDate(d.issue_date)}</dd></div>
				<div><dt>Total</dt><dd class="od-num">{formatMoney(d.total, d.currency)}</dd></div>
			</dl>
			{#if d.pdf_sha256}<p class="od-note">Document fingerprint: <span class="od-mono" style="overflow-wrap:anywhere">{d.pdf_sha256}</span></p>{/if}
		{/if}
		<p class="od-note">This page only confirms that the number, seller and total match our record. It does not show the client or the items.</p>
	</div>
</div></div>
