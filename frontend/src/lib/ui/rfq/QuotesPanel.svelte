<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import Alert from '$lib/ui/Alert.svelte';
	import SealCheck from 'phosphor-svelte/lib/SealCheck';
	import { LEVEL_NAMES, percent } from '$lib/market/format';
	import { TAGS, fmtDate, fmtQty } from '$lib/rfq/format';
	import type { Quote } from '$lib/rfq/types';

	interface Props {
		quotes: Quote[];
		sort: string;
		verified: boolean;
		selected: string[];
		canAct: boolean;
		rfqOpen: boolean;
		rfqQty: string | null;
		highlight?: string | null;
	}
	let { quotes, sort, verified, selected = $bindable(), canAct, rfqOpen, rfqQty, highlight = null }: Props = $props();

	// A revised price shows the old one struck through for 4 seconds, then the old one fades out.
	let seen = new Map<string, string>();
	let struck = $state<Record<string, string>>({});
	let fresh = $state<Record<string, boolean>>({});
	$effect(() => {
		const changes: Record<string, string> = {};
		const added: Record<string, boolean> = {};
		for (const q of quotes) {
			const old = seen.get(q.id);
			if (old !== undefined && old !== q.price) changes[q.id] = old;
			if (old === undefined && seen.size > 0) added[q.id] = true;
			seen.set(q.id, q.price);
		}
		if (Object.keys(changes).length || Object.keys(added).length) {
			struck = { ...struck, ...changes };
			fresh = { ...fresh, ...added };
			setTimeout(() => {
				struck = {};
				fresh = {};
			}, 4000);
		}
	});

	function go(patch: Record<string, string>) {
		const p = new URLSearchParams(page.url.searchParams);
		for (const [k, v] of Object.entries(patch)) (v ? p.set(k, v) : p.delete(k));
		void goto(`?${p}`, { replaceState: true, keepFocus: true, noScroll: true });
	}
	function toggle(id: string) {
		selected = selected.includes(id) ? selected.filter((x) => x !== id) : selected.length >= 5 ? selected : [...selected, id];
	}
	const total = (q: Quote) => (Number(q.price) * Number(q.qty_available)).toLocaleString('en-US', { maximumFractionDigits: 2 });
	const partial = (q: Quote) => rfqQty !== null && Number(q.qty_available) < Number(rfqQty);
</script>

<div class="rq-filters">
	<label class="inp sel"><span class="sr-only">Sort quotations</span>
		<select value={sort} onchange={(e) => go({ sort: e.currentTarget.value === 'price' ? '' : e.currentTarget.value })}>
			<option value="price">Lowest price</option><option value="lead_time">Fastest delivery</option><option value="rating">Top rated</option><option value="newest">Newest</option>
		</select>
	</label>
	<label class="chk"><input type="checkbox" checked={verified} onchange={(e) => go({ verified: e.currentTarget.checked ? '1' : '' })} /><span class="bx" aria-hidden="true"></span>Verified stores only</label>
	{#if selected.length}<span class="muted sm">{selected.length} selected for compare (up to 5)</span>{/if}
</div>

{#if quotes.length === 0}
	<div class="card rq-empty"><h2>{verified ? 'No verified quotations yet' : 'No quotes yet'}</h2><p>{rfqOpen ? 'Stores that match will see your RFQ.' : 'Nobody sent a quotation before it closed.'}</p></div>
{:else}
	<div class="rq-qgrid">
		{#each quotes as q (q.id)}
			<article class="rq-quote" class:hl={highlight === q.id || fresh[q.id]} aria-label="Quotation from {q.store?.name ?? 'a store'}">
				<label class="chk"><input type="checkbox" checked={selected.includes(q.id)} onchange={() => toggle(q.id)} aria-label="Compare quote from {q.store?.name ?? 'this store'}" /><span class="bx" aria-hidden="true"></span></label>
				<div class="rq-store">
					<b title={q.store?.name}>{q.store?.name ?? 'Store'}</b>
					<span class="muted xs row g6">{#if q.store && q.store.level >= 2}<SealCheck size={14} weight="fill" color="var(--brand)" aria-hidden="true" />{/if}{q.store ? LEVEL_NAMES[q.store.level] : ''}{#if q.store?.rating_avg} · {Number(q.store.rating_avg).toFixed(1)} ★{/if}</span>
					<div class="row g4" style="flex-wrap:wrap">{#each q.tags as t (t)}<span class="tag n">{TAGS[t] ?? t}</span>{/each}{#if q.version > 1}<span class="tag">Revised</span>{/if}{#if partial(q)}<span class="tag w">Partial quantity</span>{/if}</div>
				</div>
				<div>
					<div class="rq-price mono">{#if struck[q.id]}<s>{q.currency} {Number(struck[q.id]).toLocaleString('en-US')}</s>{/if}{q.currency} {Number(q.price).toLocaleString('en-US', { maximumFractionDigits: 4 })}</div>
					<div class="muted xs">Total {q.currency} {total(q)} · {fmtQty(q.qty_available, q.unit)}</div>
				</div>
				<div class="hide-md"><b>{q.incoterm}</b><div class="muted xs">{q.port ?? ''}</div></div>
				<div class="hide-md"><b>{q.lead_time_days === null ? 'Not set' : `${q.lead_time_days} days`}</b><div class="muted xs">Valid to {fmtDate(q.valid_until)}</div></div>
				<div class="row g8" style="flex-wrap:wrap;justify-content:flex-end">
					<a class="btn btn-o btn-sm" class:disabled={!q.thread_id || !canAct || !rfqOpen} aria-disabled={!q.thread_id || !canAct || !rfqOpen} href={q.thread_id ? `/chats/${q.thread_id}` : undefined} title={canAct ? undefined : 'Your role cannot do this'}>Negotiate</a>
					<a class="btn btn-p btn-sm" class:disabled={!q.thread_id || !canAct || !rfqOpen} aria-disabled={!q.thread_id || !canAct || !rfqOpen} href={q.thread_id ? `/chats/${q.thread_id}` : undefined} title={canAct ? 'Review the offer in chat, then accept' : 'Your role cannot do this'}>Review and accept</a>
				</div>
				{#if q.note}<p class="muted sm" style="grid-column:1/-1;white-space:pre-wrap">{q.note}</p>{/if}
			</article>
		{/each}
	</div>
	<div class="sr-only" role="status" aria-live="polite">{selected.length} quotes selected for comparison</div>
{/if}
{#if !canAct}<div style="margin-top:12px"><Alert variant="info">Your role can read this RFQ but cannot change it.</Alert></div>{/if}
