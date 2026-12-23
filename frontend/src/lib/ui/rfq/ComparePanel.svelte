<script lang="ts">
	import { call, describe } from '$lib/rfq/client';
	import { fmtDate } from '$lib/rfq/format';
	import { LEVEL_NAMES, percent } from '$lib/market/format';
	import type { CompareRow } from '$lib/rfq/types';

	let { rfqId, ids }: { rfqId: string; ids: string[] } = $props();
	let rows = $state<CompareRow[]>([]);
	let error = $state<string | null>(null);
	let loading = $state(false);

	$effect(() => {
		const wanted = [...ids];
		if (wanted.length < 2) {
			rows = [];
			return;
		}
		loading = true;
		error = null;
		const q = wanted.map((i) => `quote_ids=${encodeURIComponent(i)}`).join('&');
		call<{ items: CompareRow[] }>('GET', `rfqs/${rfqId}/compare?${q}`)
			.then((r) => (rows = r.items))
			.catch((e) => (error = describe(e)))
			.finally(() => (loading = false));
	});

	const lowest = (pick: (r: CompareRow) => number | null): Set<string> => {
		const vals = rows.map((r) => [r.quote.id, pick(r)] as const).filter((v): v is readonly [string, number] => v[1] !== null);
		if (!vals.length) return new Set();
		const min = Math.min(...vals.map((v) => v[1]));
		return new Set(vals.filter((v) => v[1] === min).map((v) => v[0]));
	};
	const sameCurrency = $derived(new Set(rows.map((r) => r.quote.currency)).size === 1);
	const cheapest = $derived(sameCurrency ? lowest((r) => Number(r.quote.price)) : new Set<string>());
	const fastest = $derived(lowest((r) => r.quote.lead_time_days));
</script>

{#if ids.length < 2}
	<div class="card rq-empty"><h2>Pick 2 to 5 quotations to compare</h2><p>Tick the boxes on the Quotes tab, then open Compare.</p></div>
{:else if error}
	<div class="rq-banner warn" role="alert">{error}</div>
{:else}
	<div class="card" style:opacity={loading ? 0.6 : 1}>
		<table class="tbl stk">
			<thead><tr><th scope="col">Term</th>{#each rows as r (r.quote.id)}<th scope="col">{r.quote.store?.name ?? 'Store'}</th>{/each}</tr></thead>
			<tbody>
				<tr><th scope="row">Unit price</th>{#each rows as r (r.quote.id)}<td class:rq-low={cheapest.has(r.quote.id)}>{r.quote.currency} {Number(r.quote.price).toLocaleString('en-US', { maximumFractionDigits: 4 })}</td>{/each}</tr>
				<tr><th scope="row">Quantity</th>{#each rows as r (r.quote.id)}<td>{Number(r.quote.qty_available).toLocaleString('en-US')} {r.quote.unit}</td>{/each}</tr>
				<tr><th scope="row">Incoterm</th>{#each rows as r (r.quote.id)}<td>{r.quote.incoterm}{r.quote.port ? `, ${r.quote.port}` : ''}</td>{/each}</tr>
				<tr><th scope="row">Lead time</th>{#each rows as r (r.quote.id)}<td class:rq-low={fastest.has(r.quote.id)}>{r.quote.lead_time_days === null ? 'Not set' : `${r.quote.lead_time_days} days`}</td>{/each}</tr>
				<tr><th scope="row">Payment terms</th>{#each rows as r (r.quote.id)}<td>{r.quote.payment_terms ?? 'Not set'}</td>{/each}</tr>
				<tr><th scope="row">Samples</th>{#each rows as r (r.quote.id)}<td>{r.quote.sample_policy === 'free' ? 'Free' : r.quote.sample_policy === 'paid' ? 'Paid' : 'Not offered'}</td>{/each}</tr>
				<tr><th scope="row">Valid until</th>{#each rows as r (r.quote.id)}<td>{fmtDate(r.quote.valid_until)}</td>{/each}</tr>
				<tr><th scope="row">Verification</th>{#each rows as r (r.quote.id)}<td>{r.quote.store ? LEVEL_NAMES[r.quote.store.level] : ''}</td>{/each}</tr>
				<tr><th scope="row">Rating</th>{#each rows as r (r.quote.id)}<td>{r.quote.store?.rating_avg ? `${Number(r.quote.store.rating_avg).toFixed(1)} ★` : 'No reviews yet'}</td>{/each}</tr>
				<tr><th scope="row">On time</th>{#each rows as r (r.quote.id)}<td>{percent(r.quote.store?.on_time_rate) ?? 'Not enough data'}</td>{/each}</tr>
				<tr><th scope="row">Certificates</th>{#each rows as r (r.quote.id)}<td style="white-space:normal">{r.certificates.length ? r.certificates.join(', ') : 'None checked'}</td>{/each}</tr>
			</tbody>
		</table>
	</div>
	{#if !sameCurrency}<p class="muted sm" style="margin-top:8px">Prices are in different currencies, so no price is marked lowest.</p>{/if}
{/if}
