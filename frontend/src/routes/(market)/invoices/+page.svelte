<script lang="ts">
	import MagnifyingGlass from 'phosphor-svelte/lib/MagnifyingGlass';
	import Disclosure from '$lib/ui/Disclosure.svelte';
	import { goto, invalidateAll } from '$app/navigation';
	import { page } from '$app/state';
	import { onMount, untrack } from 'svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	import Chip from '$lib/ui/m5/Chip.svelte';
	import { live } from '$lib/chat/live.svelte';
	import { formatMoney } from '$lib/orders/format';
	import { DOC_SHORT, plainDate } from '$lib/m5/format';
	import FileText from 'phosphor-svelte/lib/FileText';

	let { data } = $props();
	const c = $derived(data.summary.counts);
	const issued = $derived(data.view === 'issued');
	const main = $derived(data.summary.currencies[0]);
	const TABS: Array<[string, string]> = [['', 'All'], ['draft', 'Drafts'], ['sent', 'Sent'], ['paid', 'Paid'], ['overdue', 'Overdue']];
	function href(over: Record<string, string | null>) {
		const p = new URLSearchParams();
		const next = { view: data.view === 'received' ? 'received' : '', status: data.status, q: data.q, ...over };
		for (const [k, v] of Object.entries(next)) if (v) p.set(k, v);
		return `/invoices${p.size ? `?${p}` : ''}`;
	}
	let q = $state(untrack(() => data.q));
	let timer: ReturnType<typeof setTimeout> | undefined;
	function search() {
		clearTimeout(timer);
		timer = setTimeout(() => void goto(href({ q: q.trim() || null, cursor: null }), { replaceState: true, keepFocus: true }), 300);
	}
	let flash = $state<string | null>(null);
	onMount(() =>
		live.on((e) => {
			if (!['invoice.updated', 'invoice.sent', 'resync'].includes(e.name)) return;
			flash = (e.data?.invoice_id as string) ?? null;
			void invalidateAll();
			setTimeout(() => (flash = null), 700);
		})
	);
	const more = $derived(data.page.next_cursor ? `${page.url.pathname}?${new URLSearchParams({ ...(data.view === 'received' ? { view: 'received' } : {}), ...(data.status ? { status: data.status } : {}), ...(data.q ? { q: data.q } : {}), cursor: data.page.next_cursor })}` : null);
	const due = (i: (typeof data.page.items)[number]) => (i.doc_type === 'proforma' ? i.valid_until : i.due_date);
</script>

<Meta title="Invoices" description="Proforma and commercial invoices for your orders." noindex />

<div class="rq-page od-page"><div class="wrap">
	<div class="ph">
	<nav class="crumb" aria-label="Breadcrumb"><a href="/">Home</a><span aria-hidden="true">›</span><b>Invoices</b></nav>
	<div class="od-head">
		<div><h1>Invoices</h1><p>Invoices from your orders. Payments go directly between the two companies; Saudaro does not take them.</p></div>
		{#if issued}<a class="btn btn-p" href="/invoices/new">Create invoice</a>{/if}
	</div>
	</div>

	{#if data.hasOther || !issued}
		<div class="iv-seg" role="group" aria-label="Invoices">
			<a href={href({ view: null, status: null, cursor: null })} class:on={issued} aria-current={issued ? 'page' : undefined}>Issued</a>
			<a href={href({ view: 'received', status: null, cursor: null })} class:on={!issued} aria-current={!issued ? 'page' : undefined}>Received</a>
		</div>
	{/if}

	{#if issued}
		<div class="iv-tiles">
			<a class="iv-tile" class:on={data.status === 'draft'} href={href({ status: 'draft' })}><small>Drafts</small><b>{c.draft ?? 0}</b></a>
			<a class="iv-tile" class:on={data.status === 'sent'} href={href({ status: 'sent' })}><small>Sent</small><b>{c.sent ?? 0}</b></a>
			<a class="iv-tile" class:on={data.status === 'viewed'} href={href({ status: 'viewed' })}><small>Viewed</small><b>{c.viewed ?? 0}</b></a>
			<a class="iv-tile" class:on={data.status === 'overdue'} href={href({ status: 'overdue' })}><small>Overdue</small><b>{c.overdue ?? 0}</b></a>
			<a class="iv-tile" class:on={data.status === 'paid'} href={href({ status: 'paid' })}>
				<small>Paid this month</small>
				<b>{main ? formatMoney(main.paid_this_month, main.currency) : '0'}</b>
				{#if data.summary.currencies.length > 1}
					<Disclosure>{#snippet head()}+{data.summary.currencies.length - 1} more{/snippet}
						{#each data.summary.currencies.slice(1) as cu (cu.currency)}<div class="od-num">{formatMoney(cu.paid_this_month, cu.currency)}</div>{/each}
					</Disclosure>
				{/if}
			</a>
		</div>
	{/if}

	<div class="od-tabs" role="navigation" aria-label="Invoice filters">
		{#each TABS as [key, label] (key)}<a href={href({ status: key || null, cursor: null })} class:on={data.status === key} aria-current={data.status === key ? 'page' : undefined}>{label}</a>{/each}
	</div>
	<form role="search" onsubmit={(e) => { e.preventDefault(); search(); }} style="max-width:420px;margin:0 0 16px">
		<label class="inp"><MagnifyingGlass size={16} aria-hidden="true" weight="duotone" /><input type="search" bind:value={q} oninput={search} placeholder="Search number or client" aria-label="Search invoices" maxlength="60" /></label>
	</form>

	{#if !data.page.items.length}
		<div class="card rq-empty">
			<FileText size={36} weight="duotone" aria-hidden="true" />
			<h2>{data.status || data.q ? 'Nothing here' : issued ? 'No invoices yet' : 'No invoices received'}</h2>
			<p>{data.status || data.q ? 'No invoices match this filter.' : issued ? 'Create one from an order.' : 'Invoices that sellers send you will appear here.'}</p>
			{#if issued && !data.status && !data.q}<a class="btn btn-p" href="/invoices/new">Create invoice</a>{/if}
		</div>
	{:else}
		<ul class="iv-rows">
			{#each data.page.items as i (i.id)}
				<li>
					<a class="iv-row" class:flash={flash === i.id} href={i.status === 'draft' && issued ? `/invoices/new?draft=${i.id}` : `/invoices/${i.id}`} data-sveltekit-preload-data="hover">
						<span><b>{i.number ?? 'Draft'}</b><small>{DOC_SHORT[i.doc_type]}</small></span>
						<span dir="auto"><b>{i.bill_to_name ?? 'No client yet'}</b><small>Issued {plainDate(i.issue_date)}</small></span>
						<span class="hide-m"><small>{i.doc_type === 'proforma' ? 'Valid until' : 'Due'}</small><b>{plainDate(due(i)) || '—'}</b></span>
						<span class="r od-num"><b>{formatMoney(i.total, i.currency)}</b></span>
						<Chip status={i.status} />
					</a>
				</li>
			{/each}
		</ul>
		{#if more}<p style="margin-top:16px;text-align:center"><a class="btn btn-o" href={more}>Show more</a></p>{/if}
	{/if}
</div></div>
