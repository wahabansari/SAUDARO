<script lang="ts">
	import { formatMoney } from '$lib/orders/format';
	import { DOC_NAMES, plainDate } from '$lib/m5/format';
	import { TERMS } from '$lib/orders/format';

	export interface PaperDoc {
		doc_type: string; number: string | null; currency: string; issue_date: string | null; valid_until: string | null; due_date: string | null;
		issuer: string; order_number?: string | null; bill_to_name: string | null; bill_to_address: string | null; bill_to_tax_no: string | null;
		incoterm: string | null; incoterm_place: string | null; payment_terms_code: string | null; port_of_loading: string | null;
		lead_time_days: number | null; items: Array<{ description: string; hs_code: string | null; quantity: string; unit: string; unit_price: string; amount?: string }>;
		subtotal: string | null; freight: string | null; insurance: string | null; discount: string | null; total: string | null; total_words: string | null;
		terms_text: string | null; template: string; accent_color: string | null; credit_reason?: string | null; void?: boolean;
	}
	let { doc, busy = false }: { doc: PaperDoc; busy?: boolean } = $props();
	const WIDTH = 794;
	let box = $state<HTMLDivElement>();
	let paper = $state<HTMLDivElement>();
	let scale = $state(1);
	let height = $state(1000);
	$effect(() => {
		if (!box || !paper) return;
		const measure = () => {
			scale = Math.min(1, (box!.clientWidth - 16) / WIDTH);
			height = paper!.offsetHeight * scale;
		};
		measure();
		const ro = new ResizeObserver(measure);
		ro.observe(box);
		ro.observe(paper);
		return () => ro.disconnect();
	});
	const money = (v: string | null) => (v === null || v === '' ? '' : formatMoney(v, doc.currency));
	const nonZero = (v: string | null) => v !== null && v !== '' && Number(v) !== 0;
	const place = $derived([doc.incoterm, doc.incoterm_place].filter(Boolean).join(' '));
	const acc = $derived(doc.accent_color && /^#[0-9a-f]{6}$/i.test(doc.accent_color) ? doc.accent_color : '#1f4c9e');
</script>

<div class="iv-paperbox" bind:this={box} style="height:{height + 16}px;position:relative">
	{#if busy}<div class="upd" aria-hidden="true" style="position:absolute;top:0;left:0;right:0;height:3px;background:var(--brand);z-index:2"></div>{/if}
	<div class="iv-paper {doc.template}" bind:this={paper} role="document" aria-label="Invoice preview" inert style="transform:scale({scale});--acc:{acc};opacity:{busy ? 0.7 : 1}">
		<div class="hd">
			<div><h1>{DOC_NAMES[doc.doc_type]?.toUpperCase() ?? 'INVOICE'}</h1><div dir="auto">{doc.issuer}</div></div>
			<div style="text-align:right">
				<div><b>{doc.number ?? 'Number is assigned when you send'}</b></div>
				<div>Issued {plainDate(doc.issue_date)}</div>
				{#if doc.valid_until}<div>Valid until {plainDate(doc.valid_until)}</div>{/if}
				{#if doc.due_date}<div>Due {plainDate(doc.due_date)}</div>{/if}
				{#if doc.order_number}<div>Order {doc.order_number}</div>{/if}
			</div>
		</div>
		<div class="two">
			<div><h4>Bill to</h4><div dir="auto"><b>{doc.bill_to_name ?? ''}</b></div><div dir="auto" style="white-space:pre-line">{doc.bill_to_address ?? ''}</div>{#if doc.bill_to_tax_no}<div>Tax no. {doc.bill_to_tax_no}</div>{/if}</div>
			<div>
				<h4>Terms</h4>
				{#if place}<div>{place}</div>{/if}
				{#if doc.payment_terms_code}<div>{TERMS[doc.payment_terms_code] ?? doc.payment_terms_code}</div>{/if}
				{#if doc.port_of_loading}<div>Port of loading: {doc.port_of_loading}</div>{/if}
				{#if doc.lead_time_days}<div>Lead time: {doc.lead_time_days} days</div>{/if}
			</div>
		</div>
		{#if doc.credit_reason}<p><b>Reason:</b> <span dir="auto">{doc.credit_reason}</span></p>{/if}
		<table>
			<thead><tr><th>Description</th><th>HS code</th><th class="n">Qty</th><th>Unit</th><th class="n">Unit price</th><th class="n">Amount</th></tr></thead>
			<tbody>
				{#each doc.items as it, i (i)}
					<tr><td dir="auto">{it.description}</td><td>{it.hs_code ?? ''}</td><td class="n">{it.quantity}</td><td>{it.unit}</td><td class="n">{money(it.unit_price)}</td><td class="n">{money(it.amount ?? null)}</td></tr>
				{/each}
			</tbody>
		</table>
		<div class="sum">
			<div><span>Subtotal</span><span>{money(doc.subtotal)}</span></div>
			{#if nonZero(doc.freight)}<div><span>Freight</span><span>{money(doc.freight)}</span></div>{/if}
			{#if nonZero(doc.insurance)}<div><span>Insurance</span><span>{money(doc.insurance)}</span></div>{/if}
			{#if nonZero(doc.discount)}<div><span>Discount</span><span>−{money(doc.discount)}</span></div>{/if}
			<div class="t"><span>Total</span><span>{money(doc.total)}</span></div>
		</div>
		{#if doc.total_words}<p class="words">{doc.total_words}</p>{/if}
		<div class="foot">
			{#if doc.terms_text}<p dir="auto" style="white-space:pre-line">{doc.terms_text}</p>{/if}
			<p>Bank details are on the order page. The PDF shows the beneficiary, bank and the last four digits of the account.</p>
			<p>Payments go directly between the two companies. Saudaro does not take payments.</p>
		</div>
	</div>
</div>
