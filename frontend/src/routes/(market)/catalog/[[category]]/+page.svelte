<script lang="ts">
	import { goto, afterNavigate } from '$app/navigation';
	import { navigating, page } from '$app/state';
	import { flip } from 'svelte/animate';
	import CaretRight from 'phosphor-svelte/lib/CaretRight';
	import FileText from 'phosphor-svelte/lib/FileText';
	import Funnel from 'phosphor-svelte/lib/Funnel';
	import X from 'phosphor-svelte/lib/X';
	import MagnifyingGlass from 'phosphor-svelte/lib/MagnifyingGlass';
	import ProductCard from '$lib/ui/market/ProductCard.svelte';
	import FilterPanel from '$lib/ui/market/FilterPanel.svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	import { INCOTERM_GROUPS, CERTS, EMPTY, SORTS, activeCount, filtersToApiParams, filtersToUrlParams, totalFromFacets, type Filters } from '$lib/market/filters';
	import { countryName } from '$lib/market/format';
	import { gate, toasts } from '$lib/market/state.svelte';
	import type { Facets, ProductCardData } from '$lib/market/types';

	let { data } = $props();
	const f = $derived(data.filters);
	const noFilters = $derived(activeCount(f) === 0 && !f.q);
	const base = $derived(data.slug ? `/catalog/${data.slug}` : '/catalog');
	let more = $state<ProductCardData[]>([]);
	let cursor = $state<string | null>(null);
	let loadingMore = $state(false);
	let drawer = $state(false);
	let draft = $state<Filters>({ ...EMPTY });
	let draftCount = $state<number | null>(null);
	let draftMore = $state(false);
	let countTimer: ReturnType<typeof setTimeout>;

	$effect(() => {
		// A new result set (filters changed) replaces whatever was appended before.
		more = [];
		cursor = data.list.next_cursor;
	});
	afterNavigate(() => {});

	const items = $derived([...data.list.items, ...more]);
	const facets = $derived<Facets | null>(data.list.facets);
	// The API has no total. With no next page the loaded items are the total; with no filters the level facet adds up to it.
	const exact = $derived(cursor === null && more.length >= 0);
	const total = $derived(exact ? items.length : noFilters ? totalFromFacets(facets) : null);
	const dim = $derived(navigating.to !== null);
	const category = $derived(data.category);
	const title = $derived(category?.name ?? (f.q ? `Results for “${f.q}”` : 'All products'));
	const crumbs = $derived([
		...(category?.parent ? [{ href: `/catalog/${category.parent.slug}`, label: category.parent.name }] : []),
		...(category ? [{ href: '', label: category.name }] : [])
	]);
	const cats = $derived.by(() => {
		const query = filtersToUrlParams(f).toString();
		const href = (slug: string) => `/catalog/${slug}${query ? `?${query}` : ''}`;
		if (category) {
			const kids = category.children.map((c) => ({ slug: c.slug, name: c.name, count: c.product_count, active: false, href: href(c.slug) }));
			return [{ slug: category.slug, name: category.name, count: total ?? 0, active: true, href: href(category.slug) }, ...kids];
		}
		return (facets?.category ?? []).slice(0, 8).map((c) => ({ slug: c.slug, name: c.name, count: c.count, active: false, href: href(c.slug) }));
	});

	function apply(next: Filters) {
		const q = filtersToUrlParams(next).toString();
		void goto(`${base}${q ? `?${q}` : ''}`, { replaceState: true, keepFocus: true, noScroll: true });
	}
	const clear = () => apply({ ...EMPTY, q: f.q });

	const chips = $derived.by(() => {
		const out: Array<{ key: string; label: string; remove: Filters }> = [];
		if (f.q) out.push({ key: 'q', label: `“${f.q}”`, remove: { ...f, q: '', sort: f.sort === 'relevant' ? '' : f.sort } });
		const groupsOn = INCOTERM_GROUPS.filter((g) => g.codes.every((c) => f.incoterm.includes(c)));
		const loose = f.incoterm.filter((c) => !groupsOn.some((g) => g.codes.includes(c)));
		for (const g of groupsOn) out.push({ key: `i-${g.label}`, label: g.label, remove: { ...f, incoterm: f.incoterm.filter((c) => !g.codes.includes(c)) } });
		for (const c of loose) out.push({ key: `i-${c}`, label: c, remove: { ...f, incoterm: f.incoterm.filter((x) => x !== c) } });
		for (const c of f.cert) out.push({ key: `c-${c}`, label: CERTS.find((x) => x.code === c)?.label ?? c, remove: { ...f, cert: f.cert.filter((x) => x !== c) } });
		for (const o of f.origin) out.push({ key: `o-${o}`, label: countryName(o), remove: { ...f, origin: f.origin.filter((x) => x !== o) } });
		if (f.price_min || f.price_max) out.push({ key: 'price', label: `${f.currency || 'USD'} ${f.price_min || '0'}–${f.price_max || '∞'}`, remove: { ...f, price_min: '', price_max: '' } });
		if (f.moq_min || f.moq_max) out.push({ key: 'moq', label: `MOQ up to ${f.moq_max} ${f.moq_unit}`, remove: { ...f, moq_min: '', moq_max: '', moq_unit: '' } });
		if (f.lead_days_max) out.push({ key: 'lead', label: `Up to ${f.lead_days_max} days`, remove: { ...f, lead_days_max: '' } });
		if (f.verified) out.push({ key: 'v', label: 'Verified only', remove: { ...f, verified: false } });
		if (f.samples) out.push({ key: 's', label: 'Samples', remove: { ...f, samples: false } });
		if (f.negotiable) out.push({ key: 'n', label: 'Negotiable', remove: { ...f, negotiable: false } });
		if (f.lc) out.push({ key: 'l', label: 'Accepts L/C', remove: { ...f, lc: false } });
		return out;
	});

	async function loadMore() {
		if (!cursor || loadingMore) return;
		loadingMore = true;
		const params = filtersToApiParams(f, { limit: '24', cursor, ...(data.slug ? { category: data.slug } : {}) });
		try {
			const res = await fetch(`/api/v1/products?${params}`);
			if (res.status === 429) {
				gate.show('to see more results');
				return;
			}
			if (res.status === 400 || res.status === 422) {
				toasts.push('Results refreshed');
				apply(f);
				return;
			}
			if (!res.ok) throw new Error(String(res.status));
			const next = await res.json();
			more = [...more, ...next.items];
			cursor = next.next_cursor;
			if (next.sign_in_for_more && !data.signedIn) gate.show('to see more results');
		} catch {
			toasts.push('We could not load more. Please try again.');
		} finally {
			loadingMore = false;
		}
	}

	// The filter drawer works on a copy and applies it with one button; the count comes from a one-item request.
	function openDrawer() {
		draft = { ...f };
		draftCount = total;
		draftMore = total === null;
		drawer = true;
	}
	function change(next: Filters) {
		draft = next;
		clearTimeout(countTimer);
		countTimer = setTimeout(async () => {
			try {
				const res = await fetch(`/api/v1/products?${filtersToApiParams(next, { limit: '48', ...(data.slug ? { category: data.slug } : {}) })}`);
				if (res.ok) {
					const body = (await res.json()) as { items: unknown[]; next_cursor: string | null };
					draftCount = body.items.length;
					draftMore = body.next_cursor !== null;
				}
			} catch {
				draftCount = null;
			}
		}, 300);
	}
</script>

<Meta
	title={category ? `${category.name} exporters and products` : f.q ? `Results for ${f.q}` : 'Browse products'}
	description={category ? `Browse ${category.name} products from document-checked exporters on Saudaro.` : 'Search products from document-checked exporters and compare supplier terms on Saudaro.'}
	noindex={chips.length > 1}
	canonical={page.url.origin + base}
/>

<div class="wrap">
	<nav class="crumb" aria-label="Breadcrumb">
		<a href="/">Home</a><CaretRight size={13} aria-hidden="true" /><a href="/catalog">Catalog</a>
		{#each crumbs as c, i (c.label)}<CaretRight size={13} aria-hidden="true" />{#if c.href && i < crumbs.length - 1}<a href={c.href}>{c.label}</a>{:else}<b>{c.label}</b>{/if}{/each}
	</nav>
	<div class="row sp head2">
		<div>
			<h1 style="font-size:32px;font-weight:600">{title}</h1>
			<p class="muted" style="margin-top:4px">{#if total !== null}Showing 1 to {items.length} of {total.toLocaleString('en-US')} listing{total === 1 ? '' : 's'}{:else}Showing 1 to {items.length}, more available{/if}</p>
		</div>
		<a class="btn btn-o" href="/rfqs/new" onclick={(e) => { e.preventDefault(); gate.show('to post an RFQ'); }}><FileText size={18} weight="duotone" aria-hidden="true" />Can’t find it? Post an RFQ</a>
	</div>

	<div class="layout">
		<aside class="side" aria-label="Filters"><FilterPanel value={f} {facets} {cats} catTitle="Category" onchange={apply} onclear={clear} /></aside>
		<div class="col g16" style="min-width:0">
			<div class="row sp card bar">
				<div class="row g8 wrapf">
					<button type="button" class="btn btn-o btn-sm filt" onclick={openDrawer}><Funnel size={16} weight="duotone" aria-hidden="true" />Filters{#if activeCount(f)} ({activeCount(f)}){/if}</button>
					{#each chips as c (c.key)}
						<span class="tag lg chip" animate:flip={{ duration: 150 }}>{c.label}<button type="button" aria-label="Remove {c.label}" onclick={() => apply(c.remove)}><X size={12} aria-hidden="true" /></button></span>
					{/each}
					{#if chips.length > 1}<button type="button" class="lnkb sm b6" onclick={clear}>Clear all</button>{/if}
				</div>
				<label class="row g8 sm muted" style="flex:none">Sort by
					<span class="inp sel" style="height:36px;min-width:170px;border-radius:999px;font-size:13px">
						<select aria-label="Sort" value={f.sort || (f.q ? 'relevant' : 'newest')} onchange={(e) => apply({ ...f, sort: (e.currentTarget as HTMLSelectElement).value })}>
							{#each SORTS.filter(([k]) => k !== 'relevant' || f.q) as [k, label] (k)}<option value={k}>{label}</option>{/each}
						</select>
					</span>
				</label>
			</div>

			{#if items.length === 0}
				<div class="card empty col g12">
					<MagnifyingGlass size={32} weight="duotone" aria-hidden="true" />
					<h2 style="font-size:20px">No products match these filters</h2>
					{#if chips.length}<div class="row g8 wrapf" style="justify-content:center">{#each chips as c (c.key)}<span class="tag lg chip">{c.label}<button type="button" aria-label="Remove {c.label}" onclick={() => apply(c.remove)}><X size={12} aria-hidden="true" /></button></span>{/each}</div>{/if}
					<div class="row g12" style="justify-content:center">
						{#if !noFilters}<button class="btn btn-p" type="button" onclick={clear}>Clear all filters</button>{/if}
						<a class="btn btn-o" href="/rfqs/new" onclick={(e) => { e.preventDefault(); gate.show('to post an RFQ'); }}>Post an RFQ</a>
					</div>
				</div>
			{:else}
				<div class="grid" class:dim aria-busy={dim}>
					{#each items as p (p.id)}<ProductCard {p} signedIn={data.signedIn} selectable />{/each}
				</div>
				<div class="col g8" style="align-items:center;padding:12px 0 28px">
					{#if cursor}<button type="button" class="btn btn-o" disabled={loadingMore} onclick={loadMore}>{loadingMore ? 'Loading…' : 'Load more'}</button>{/if}
					<span class="muted sm">Showing {items.length}{total !== null ? ` of ${total.toLocaleString('en-US')}` : ' so far'}</span>
				</div>
			{/if}
		</div>
	</div>
</div>

{#if drawer}
	<div class="ovb" onclick={() => (drawer = false)} aria-hidden="true"></div>
	<div class="drawer" role="dialog" aria-modal="true" aria-label="Filters">
		<div class="row sp dh"><b style="font-size:17px">Filters</b><button class="ibtn" type="button" aria-label="Close filters" onclick={() => (drawer = false)}><X size={16} aria-hidden="true" /></button></div>
		<div class="dbody"><FilterPanel value={draft} {facets} {cats} onchange={change} onclear={() => change({ ...EMPTY, q: f.q })} /></div>
		<div class="df"><button class="btn btn-p btn-lg w100" type="button" onclick={() => { drawer = false; apply(draft); }}>{draftCount === null ? 'Show products' : `Show ${draftCount.toLocaleString('en-US')}${draftMore ? '+' : ''} product${draftCount === 1 && !draftMore ? '' : 's'}`}</button></div>
	</div>
{/if}

<style>
	.head2 {
		margin-bottom: 20px;
		gap: 16px;
		flex-wrap: wrap;
	}
	.layout {
		display: grid;
		grid-template-columns: 268px minmax(0, 1fr);
		gap: 32px;
		padding-bottom: 64px;
	}
	.side {
		position: sticky;
		top: 88px;
		align-self: start;
		max-height: calc(100vh - 104px);
		overflow: auto;
		padding-right: 6px;
	}
	.bar {
		padding: 10px 14px;
		background: var(--s1);
		gap: 12px;
		flex-wrap: wrap;
	}
	.chip {
		background: var(--tint);
		border-color: var(--tint-l);
		color: #1f4c9e;
		gap: 6px;
		animation: chipin 150ms var(--ease-out);
	}
	.chip button {
		border: 0;
		background: none;
		cursor: pointer;
		display: grid;
		color: inherit;
		padding: 0;
	}
	.lnkb {
		background: none;
		border: 0;
		color: var(--brand);
		cursor: pointer;
	}
	.filt {
		display: none;
	}
	.grid {
		display: grid;
		grid-template-columns: repeat(3, minmax(0, 1fr));
		gap: 16px;
		transition: opacity 120ms;
	}
	.grid.dim {
		opacity: 0.6;
	}
	.empty {
		padding: 48px 24px;
		align-items: center;
		text-align: center;
		color: var(--muted);
	}
	.empty h2 {
		color: var(--ink);
	}
	.ovb {
		position: fixed;
		inset: 0;
		background: rgba(11, 27, 58, 0.4);
		z-index: 200;
		animation: fadein 260ms;
	}
	.drawer {
		position: fixed;
		z-index: 210;
		background: #fff;
		display: flex;
		flex-direction: column;
		left: 0;
		top: 0;
		bottom: 0;
		width: min(380px, 100vw);
		animation: slidein 260ms var(--ease-out);
	}
	.dh {
		padding: 16px 20px;
		border-bottom: 1px solid var(--line);
	}
	.dbody {
		flex: 1;
		overflow: auto;
		padding: 8px 20px;
	}
	.df {
		padding: 14px 20px;
		border-top: 1px solid var(--line);
	}
	@keyframes chipin {
		from {
			opacity: 0;
			transform: scale(0.9);
		}
	}
	@keyframes fadein {
		from {
			opacity: 0;
		}
	}
	@keyframes slidein {
		from {
			transform: translateX(-100%);
		}
	}
	@media (max-width: 1024px) {
		.layout {
			grid-template-columns: 1fr;
		}
		.side {
			display: none;
		}
		.filt {
			display: inline-flex;
		}
		.grid {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}
	}
	@media (max-width: 640px) {
		.grid {
			grid-template-columns: 1fr;
		}
		.drawer {
			top: auto;
			width: 100%;
			max-height: 88vh;
			border-radius: 18px 18px 0 0;
			animation-name: slideup;
		}
		@keyframes slideup {
			from {
				transform: translateY(100%);
			}
		}
	}
	@media (prefers-reduced-motion: reduce) {
		.drawer,
		.ovb,
		.chip {
			animation: none;
		}
	}
</style>
