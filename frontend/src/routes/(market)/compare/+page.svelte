<script lang="ts">
	import { goto } from '$app/navigation';
	import { onMount } from 'svelte';
	import CaretRight from 'phosphor-svelte/lib/CaretRight';
	import X from 'phosphor-svelte/lib/X';
	import Scales from 'phosphor-svelte/lib/Scales';
	import ChatCircle from 'phosphor-svelte/lib/ChatCircle';
	import VerifiedBadge from '$lib/ui/market/VerifiedBadge.svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	import { countryName, initials, percent } from '$lib/market/format';
	import { compare, gate } from '$lib/market/state.svelte';
	import type { StoreDetail } from '$lib/market/types';

	let { data } = $props();
	const stores = $derived(data.stores);

	// Without ?stores= the page falls back to the list kept in this browser.
	onMount(() => {
		if (data.requested === 0 && compare.slugs.length) void goto(`/compare?stores=${compare.slugs.join(',')}`, { replaceState: true });
	});
	function drop(slug: string) {
		compare.remove(slug);
		const rest = stores.filter((s) => s.slug !== slug).map((s) => s.slug);
		void goto(rest.length ? `/compare?stores=${rest.join(',')}` : '/compare', { replaceState: true, noScroll: true });
	}
	const num = (v: string | null) => (v === null ? null : Number(v));
	function best(pick: (s: StoreDetail) => number | null, low = false): string | null {
		const rated = stores.map((s) => [s.slug, pick(s)] as const).filter((r): r is readonly [string, number] => r[1] !== null && r[1] > 0);
		if (rated.length < 2) return null;
		return rated.reduce((a, b) => ((low ? b[1] < a[1] : b[1] > a[1]) ? b : a))[0];
	}
	const fastest = $derived(best((s) => num(s.stats.avg_reply_hours), true));
	const onTime = $derived(best((s) => num(s.stats.on_time_rate)));
	const orders = $derived(best((s) => s.stats.deals_completed));
	const tags = (s: StoreDetail) => [s.slug === fastest && 'Fastest to reply', s.slug === onTime && 'Most on time', s.slug === orders && 'Most orders'].filter(Boolean) as string[];
	const NA = 'Not provided';
	const rows = $derived([
		['Location', (s: StoreDetail) => `${s.city ? s.city + ', ' : ''}${countryName(s.country)}`],
		['Verification', (s: StoreDetail) => ['Not verified', 'Registered', 'Verified', 'Verified+'][s.level] ?? NA],
		['Supplier type', (s: StoreDetail) => (s.supplier_type ? s.supplier_type[0].toUpperCase() + s.supplier_type.slice(1) : NA)],
		['Main products', (s: StoreDetail) => s.main_products ?? NA],
		['Certificates', (s: StoreDetail) => (s.certificates.length ? s.certificates.map((c) => c.name).join(', ') : NA)],
		['Response rate', (s: StoreDetail) => percent(s.stats.response_rate) ?? NA],
		['Reply time', (s: StoreDetail) => (s.stats.avg_reply_hours ? `Within ${Math.round(Number(s.stats.avg_reply_hours))} h` : NA)],
		['On-time shipment', (s: StoreDetail) => percent(s.stats.on_time_rate) ?? NA],
		['Years on Saudaro', (s: StoreDetail) => (s.years_on_saudaro > 0 ? String(s.years_on_saudaro) : '< 1')],
		['Orders completed', (s: StoreDetail) => (s.stats.deals_completed !== null ? String(s.stats.deals_completed) : NA)],
		['Export markets', (s: StoreDetail) => (s.export_markets.length ? String(s.export_markets.length) : NA)],
		['Products listed', (s: StoreDetail) => String(s.product_count)]
	] as Array<[string, (s: StoreDetail) => string]>);
	const ask = () => (data.signedIn ? void goto('/rfqs/new') : gate.show('to message a seller'));
</script>

<Meta title="Compare suppliers" description="Compare suppliers side by side: verification, certificates, response and delivery record." noindex />

<section class="band">
	<div class="mesh"><i></i><i></i><i></i></div>
	<div class="wrap">
		<nav class="crumb" aria-label="Breadcrumb"><a href="/">Home</a><CaretRight size={13} aria-hidden="true" /><b>Compare suppliers</b></nav>
		<div class="col g16"><h1>Compare suppliers side by side</h1><p class="muted" style="max-width:720px">Figures come from each store’s record on Saudaro. Prices are set per product and confirmed in a formal quotation.</p></div>
	</div>
</section>

<section class="sec" style="padding-top:32px">
	<div class="wrap col g20">
		{#if stores.length >= 1}
			<div class="heads" style="--n:{stores.length}">
				{#each stores as s (s.slug)}
					<div class="card pad col g10">
						<div class="row g12"><span class="avatar">{initials(s.name)}</span><span class="grow"><a href="/s/{s.slug}"><b>{s.name}</b></a><div class="muted xs">{s.city ? `${s.city}, ` : ''}{countryName(s.country)}</div></span>
							<button class="ibtn" type="button" aria-label="Remove {s.name}" onclick={() => drop(s.slug)}><X size={16} aria-hidden="true" weight="duotone" /></button></div>
						<div class="row g8 wrapf"><VerifiedBadge level={s.level} />{#each tags(s) as t (t)}<span class="tag b">{t}</span>{/each}</div>
					</div>
				{/each}
			</div>
			<div class="card" style="overflow-x:auto">
				<table class="tbl stk">
					<thead><tr><th scope="col">Compare</th>{#each stores as s (s.slug)}<th scope="col">{s.name}</th>{/each}</tr></thead>
					<tbody>
						{#each rows as [label, get] (label)}<tr><th scope="row"><b>{label}</b></th>{#each stores as s (s.slug)}{@const v = get(s)}<td class:na={v === NA}>{v}</td>{/each}</tr>{/each}
						<tr><td></td>{#each stores as s (s.slug)}<td><button class="btn btn-p btn-sm" type="button" onclick={ask}><ChatCircle size={15} weight="duotone" aria-hidden="true" />Message seller</button></td>{/each}</tr>
					</tbody>
				</table>
			</div>
			{#if stores.length < 4}<p class="muted sm">Add up to {4 - stores.length} more from <a class="b6" href="/stores">the stores list</a> using the compare checkbox.</p>{/if}
		{:else}
			<div class="card empty col g12"><Scales size={34} weight="duotone" aria-hidden="true" /><h2 style="font-size:20px">Nothing to compare yet</h2><p>Tick “Compare” on two to four stores, then come back here.</p><a class="btn btn-p" href="/stores">Browse stores</a></div>
		{/if}
	</div>
</section>

<style>
	.heads {
		display: grid;
		grid-template-columns: repeat(var(--n), minmax(220px, 1fr));
		gap: 16px;
		overflow-x: auto;
	}
	th[scope='row'] {
		font-weight: 600;
		text-align: left;
	}
	.na {
		color: var(--muted);
	}
	.empty {
		align-items: center;
		text-align: center;
		padding: 56px 24px;
		color: var(--muted);
	}
	.empty h2 {
		color: var(--ink);
	}
</style>
