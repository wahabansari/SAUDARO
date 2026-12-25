<script lang="ts">
	import StateMessage from '$lib/ui/StateMessage.svelte';
	import { goto } from '$app/navigation';
	import { page, navigating } from '$app/state';
	import ListSkeleton from '$lib/ui/ListSkeleton.svelte';
	import Select from '$lib/ui/Select.svelte';
	import Plus from 'phosphor-svelte/lib/Plus';
	import X from 'phosphor-svelte/lib/X';
	import CaretRight from 'phosphor-svelte/lib/CaretRight';
	import MapPin from 'phosphor-svelte/lib/MapPin';
	import ShareNetwork from 'phosphor-svelte/lib/ShareNetwork';
	import ChatCircle from 'phosphor-svelte/lib/ChatCircle';
	import FileText from 'phosphor-svelte/lib/FileText';
	import SealCheck from 'phosphor-svelte/lib/SealCheck';
	import Timer from 'phosphor-svelte/lib/Timer';
	import Truck from 'phosphor-svelte/lib/Truck';
	import Package from 'phosphor-svelte/lib/Package';
	import Globe from 'phosphor-svelte/lib/Globe';
	import Certificate from 'phosphor-svelte/lib/Certificate';
	import Arrow from '$lib/ui/Arrow.svelte';
	import Star from 'phosphor-svelte/lib/Star';
	import MagnifyingGlass from 'phosphor-svelte/lib/MagnifyingGlass';
	import ProductCard from '$lib/ui/market/ProductCard.svelte';
	import VerifiedBadge from '$lib/ui/market/VerifiedBadge.svelte';
	import Heart from '$lib/ui/market/Heart.svelte';
	import Stars from '$lib/ui/market/Stars.svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	import { countryName, initials, percent } from '$lib/market/format';
	import { chatAboutProduct } from '$lib/chat/open';
	import { gate, toasts } from '$lib/market/state.svelte';
	import type { ProductCardData } from '$lib/market/types';

	let { data } = $props();
	const s = $derived(data.store);
	const stats = $derived(s.stats);
	const TABS: Array<[string, string]> = [['products', 'Products'], ['about', 'About'], ['certificates', 'Certificates'], ['reviews', 'Reviews'], ['faq', 'FAQ and contact']];
	let more = $state<ProductCardData[]>([]);
	let cursor = $state<string | null>(null);
	let loading = $state(false);
	let text = $state('');
	$effect(() => {
		more = [];
		cursor = data.products?.next_cursor ?? null;
		text = data.filters.q;
	});
	const items = $derived([...(data.products?.items ?? []), ...more]);
	const groups = $derived(data.products?.facets?.category ?? []);

	const nav = $derived(navigating.to && navigating.to.url.pathname === page.url.pathname ? navigating.to : null);
	const loadingTab = $derived(nav ? nav.url.searchParams.get('tab') ?? 'products' : null);
	const listLoading = $derived(Boolean(nav));
	const tags = $derived(data.filters.tags as string[]);
	let tagText = $state('');
	function addTag() {
		const t = tagText.trim().slice(0, 40);
		if (!t || tags.some((x) => x.toLowerCase() === t.toLowerCase()) || tags.length >= 6) return;
		tagText = '';
		go({ tags: [...tags, t].join(',') });
	}
	const dropTag = (t: string) => go({ tags: tags.filter((x) => x !== t).join(',') });
	function go(patch: Record<string, string>) {
		const p = new URLSearchParams(page.url.searchParams);
		for (const [k, v] of Object.entries(patch)) v ? p.set(k, v) : p.delete(k);
		void goto(`?${p}`, { replaceState: true, keepFocus: true, noScroll: true });
	}
	let timer: ReturnType<typeof setTimeout>;
	const typed = () => {
		clearTimeout(timer);
		timer = setTimeout(() => go({ q: text.trim().length >= 2 ? text.trim() : '' }), 350);
	};
	async function loadMore() {
		if (!cursor || loading) return;
		loading = true;
		try {
			const q = new URLSearchParams({ limit: '12', cursor });
			const words = [data.filters.q, ...tags].filter(Boolean).join(' ');
			if (words) q.set('q', words);
			if (data.filters.group) q.set('group', data.filters.group);
			if (data.filters.sort) q.set('sort', data.filters.sort);
			const res = await fetch(`/api/v1/stores/${s.slug}/products?${q}`);
			if (res.status === 429) return gate.show('to see more products');
			if (!res.ok) throw new Error(String(res.status));
			const next = await res.json();
			more = [...more, ...next.items];
			cursor = next.next_cursor;
		} catch {
			toasts.push('We could not load more. Please try again.');
		} finally {
			loading = false;
		}
	}
	async function share() {
		const url = page.url.origin + page.url.pathname;
		if (navigator.share && matchMedia('(pointer: coarse)').matches) {
			try {
				return await navigator.share({ title: s.name, url });
			} catch {
				return;
			}
		}
		try {
			await navigator.clipboard.writeText(url);
			toasts.push('Link copied');
		} catch {
			toasts.push(url);
		}
	}
	function ask(what: string, reason: string) {
		if (!data.signedIn) return gate.show(reason);
		if (what !== 'Chat') return void goto('/rfqs/new');
		const first = items[0];
		if (first) void chatAboutProduct(first.id);
		else toasts.push('This store has no products to chat about yet. Send it an RFQ instead.');
	}
	const tiles = $derived(
		[
			[Timer, 't-a', 'Response rate', percent(stats.response_rate), stats.avg_reply_hours ? `Replies within ${Math.round(Number(stats.avg_reply_hours))} h` : 'Last 12 months'],
			[Truck, 't-g', 'On-time shipment', percent(stats.on_time_rate), 'Last 12 months'],
			[Package, 't-b', 'Completed orders', stats.deals_completed !== null ? String(stats.deals_completed) : null, 'Through Saudaro'],
			[Globe, 't-v', 'Export markets', stats.export_markets_count !== null ? String(stats.export_markets_count) : null, 'Countries']
		].filter((t) => t[3] !== null) as Array<[typeof Timer, string, string, string, string]>
	);
	const month = (iso: string) => new Date(iso).toLocaleDateString('en-GB', { month: 'short', year: 'numeric' });
	const expired = (iso: string) => new Date(iso) < new Date();
</script>

<Meta title={`${s.name}${s.city ? `, ${s.city}` : ''}`} description={s.about ?? `${s.name} is an exporter on Saudaro. See its products, certificates and verification level.`} image={s.cover} />

<div class="wrap">
	<div class="ph sp-ph">
		{#if s.cover}<img class="sp-cov" src={s.cover} alt="" />{/if}
		<nav class="crumb" aria-label="Breadcrumb"><a href="/">Home</a><CaretRight size={13} aria-hidden="true" /><a href="/stores">Stores</a><CaretRight size={13} aria-hidden="true" /><b>{s.name}</b></nav>
		<div class="idrow">
			<span class="avatar big">{#if s.logo}<img src={s.logo} alt="" />{:else}{initials(s.name)}{/if}</span>
			<div class="grow col g8" style="min-width:260px">
				<div class="row g10 wrapf"><h1 style="font-size:28px;font-weight:600">{s.name}</h1><VerifiedBadge level={s.level} large />
					{#if stats.response_rate && Number(stats.response_rate) >= 0.9}<span class="tag b">Top responder</span>{/if}</div>
				<div class="row g16 sm muted wrapf">
					<span class="row g6"><MapPin size={15} weight="duotone" aria-hidden="true" />{s.city ? `${s.city}, ` : ''}{countryName(s.country)}</span>
					{#if stats.rating_count}<span class="row g6" style="color:var(--ink)"><Stars avg={stats.rating_avg} count={stats.rating_count} /></span>{/if}
					{#if s.years_on_saudaro > 0}<span>On Saudaro {s.years_on_saudaro} {s.years_on_saudaro === 1 ? 'year' : 'years'}</span>{/if}
				</div>
			</div>
			<div class="row g10 wrapf">
				<button class="btn btn-o" type="button" onclick={share}><ShareNetwork size={18} weight="duotone" aria-hidden="true" />Share</button>
				<span class="savebtn"><Heart kind="stores" id={s.slug} label={s.name} /></span>
				<button class="btn btn-o" type="button" onclick={() => ask('Chat', 'to chat with this store')}><ChatCircle size={18} weight="duotone" aria-hidden="true" />Chat</button>
				<button class="btn btn-p" type="button" onclick={() => ask('Sending an RFQ', 'to send an RFQ')}><FileText size={18} weight="duotone" aria-hidden="true" />Send RFQ</button>
			</div>
		</div>
		{#if tiles.length}
			<div class="sp-tiles">
				{#each tiles as [Icon, tone, label, value, note] (label)}
					<div><span class="avatar {tone}" style="width:40px;height:40px"><Icon size={19} weight="duotone" aria-hidden="true" /></span><span><div class="muted xs">{label}</div><b style="font-size:18px;font-weight:600">{value}</b> <span class="muted xs">· {note}</span></span></div>
				{/each}
			</div>
		{/if}
		<a class="row g10 sm pass" href="/s/{s.slug}/passport"><SealCheck size={18} weight="duotone" aria-hidden="true" />View the deal passport: delivery record, disputes and reviews from completed deals<Arrow /></a>
	</div>

	<div class="stab" role="tablist">
		<div class="in">
			{#each TABS as [id, label] (id)}<a class="t" class:on={data.tab === id} role="tab" aria-selected={data.tab === id} href="?tab={id}" onclick={(e) => { e.preventDefault(); go({ tab: id === 'products' ? '' : id }); }}>{label}{#if id === 'reviews' && s.review_count}<span class="tag">{s.review_count}</span>{/if}</a>{/each}
			<span class="grow"></span>
			<button class="btn btn-p btn-sm" type="button" onclick={() => ask('Sending an RFQ', 'to send an RFQ')}>Send RFQ to this store</button>
		</div>
	</div>

	<div class="body">
		<div class="col g24" style="min-width:0">
			{#if listLoading && loadingTab !== data.tab}
				<ListSkeleton kind="cards" count={4} />
			{:else if data.tab === 'products'}
				<section>
					<div class="row sp wrapf sp-tools"><h2 style="font-size:22px">Products <span class="muted" style="font-weight:500;font-size:16px">{s.product_count}</span></h2>
						<div class="row g10 wrapf">
							<div class="inp sp-add"><MagnifyingGlass size={16} aria-hidden="true" weight="duotone" /><input type="search" placeholder="Search in this store" aria-label="Search in this store" bind:value={text} oninput={typed} maxlength="80" /></div>
							<div style="width:190px"><Select fill label="Sort" value={data.filters.sort} options={[['', 'Newest'], ['price_asc', 'Price, low to high'], ['price_desc', 'Price, high to low'], ['moq_asc', 'Lowest minimum order']]} onchange={(v) => go({ sort: v })} /></div>
						</div>
					</div>
					{#if listLoading}
						<ListSkeleton kind="cards" count={4} />
					{:else if items.length}
						<div class="grid3">{#each items as p (p.id)}<ProductCard {p} signedIn={data.signedIn} />{/each}</div>
						{#if cursor}<div style="display:flex;justify-content:center;padding-top:24px"><button class="btn btn-o" type="button" disabled={loading} onclick={loadMore}>{loading ? 'Loading…' : 'Load more'}</button></div>{/if}
					{:else}<StateMessage icon={Package} title={data.filters.q || data.filters.group ? 'No products match' : 'No products published yet'} text={data.filters.q || data.filters.group ? 'Try another word or clear the filter.' : 'This store has not published a listing yet. You can still send it an RFQ.'} />{/if}
				</section>
			{:else if data.tab === 'about'}
				<section class="col g16"><h2 style="font-size:22px">About {s.name}</h2>
					{#if s.about}<p style="line-height:1.65;white-space:pre-line">{s.about}</p>{:else}<p class="muted">The store has not added a description yet.</p>{/if}
					<div class="card pad24 col g12">
						{#if s.year_established}<div class="row sp"><span class="muted">Year established</span><b>{s.year_established}</b></div>{/if}
						{#if s.employees_band}<div class="row sp"><span class="muted">Employees</span><b>{s.employees_band}</b></div>{/if}
						{#if s.supplier_type}<div class="row sp"><span class="muted">Supplier type</span><b style="text-transform:capitalize">{s.supplier_type}</b></div>{/if}
						{#if s.main_products}<div class="row sp"><span class="muted">Main products</span><b style="text-align:right">{s.main_products}</b></div>{/if}
						{#if s.export_markets.length}<div class="row sp" style="align-items:flex-start"><span class="muted">Export markets</span><b style="text-align:right;max-width:70%">{s.export_markets.map(countryName).join(', ')}</b></div>{/if}
					</div>
				</section>
			{:else if data.tab === 'certificates'}
				<section class="col g16"><h2 style="font-size:22px">Certificates</h2>
					{#if s.certificates.length}
						<div class="col g12">{#each s.certificates as c (c.code + c.valid_to)}
							<div class="card row g12 pad" class:exp={expired(c.valid_to)}><span class="t-v ic"><Certificate size={22} weight="duotone" aria-hidden="true" /></span><span class="grow"><b>{c.name}</b><div class="muted sm">{expired(c.valid_to) ? 'Expired' : 'Valid to'} {month(c.valid_to)}</div></span>{#if expired(c.valid_to)}<span class="tag">Expired</span>{:else if c.checked}<span class="tag n"><SealCheck size={13} aria-hidden="true" weight="duotone" />Checked</span>{/if}</div>
						{/each}</div>
					{:else}<StateMessage icon={Certificate} title="No certificates listed yet" text="This store has not added a certificate. Ask for documents in a message before you order." />{/if}
				</section>
			{:else if data.tab === 'reviews'}
				<section class="col g16"><h2 style="font-size:22px">Reviews from completed orders</h2>
					{#if data.reviews && data.reviews.count > 0}
						{#each data.reviews.items as r, i (i)}
							<div class="card pad24 col g10"><div class="row sp"><span class="row g10"><span class="avatar round">{initials(r.author ?? 'Buyer')}</span><span><b>{r.author ?? 'Verified buyer'}</b><div class="muted xs">Verified buyer{r.country ? ` · ${countryName(r.country)}` : ''}, {month(r.month + '-01')}</div></span></span>
								<span class="row g4" aria-label="{r.rating} out of 5">{#each Array(5) as _, k (k)}<Star size={15} weight={k < r.rating ? 'fill' : 'regular'} color="#E8A317" aria-hidden="true" />{/each}</span></div>{#if r.text}<p class="muted">{r.text}</p>{/if}</div>
						{/each}
					{:else}<p class="muted">Reviews come only from completed orders. This store has none yet.</p>{/if}
				</section>
			{:else}
				<section class="col g16"><h2 style="font-size:22px">FAQ and contact</h2>
					<div class="card pad24 col g12"><p>All contact goes through chat, so every message stays attached to your deal. We do not show email addresses or phone numbers.</p><div class="row g10"><button class="btn btn-p" type="button" onclick={() => ask('Chat', 'to chat with this store')}><ChatCircle size={18} weight="duotone" aria-hidden="true" />Chat with the store</button></div></div>
				</section>
			{/if}
		</div>

		<aside class="col g16">
			{#if data.tab === 'products'}
			<div class="card pad24 col g12">
				<h3>Filter by tags</h3>
				{#if groups.length > 1}<Select fill label="Category" placeholder="Choose a category" value="" options={groups.filter((g) => g.slug !== data.filters.group).map((g): [string, string] => [g.slug, `${g.name} (${g.count})`])} onchange={(v) => v && go({ group: v })} />{/if}
				<div class="inp"><input type="text" placeholder="Add your own tag" aria-label="Add a custom tag" bind:value={tagText} onkeydown={(e) => { if (e.key === 'Enter') { e.preventDefault(); addTag(); } }} maxlength="40" /><button type="button" class="sp-plus" aria-label="Add tag" disabled={!tagText.trim()} onclick={addTag}><Plus size={14} weight="bold" aria-hidden="true" /></button></div>
				{#if data.filters.group || tags.length}
					<div class="row g8 wrapf">
						{#if data.filters.group}<span class="tag lg b sp-chip">{groups.find((g) => g.slug === data.filters.group)?.name ?? data.filters.group}<button type="button" aria-label="Remove category" onclick={() => go({ group: '' })}><X size={12} weight="bold" aria-hidden="true" /></button></span>{/if}
						{#each tags as t (t)}<span class="tag lg b sp-chip">{t}<button type="button" aria-label="Remove {t}" onclick={() => dropTag(t)}><X size={12} weight="bold" aria-hidden="true" /></button></span>{/each}
					</div>
				{:else}<p class="muted sm">Pick a category or add a word like “organic”. Chosen tags appear here.</p>{/if}
			</div>
			{/if}
			<div class="card pad24 col g12">
				<h3>Verification</h3>
				<div class="row g8 wrapf"><VerifiedBadge level={s.level} large /></div>
				<p class="muted sm">{s.level >= 2 ? 'Staff reviewed this store’s registration, tax number, bank letter and certificates.' : 'This store confirmed its email and recorded its company. Documents have not been reviewed yet.'}{s.verified_until ? ` Valid until ${month(s.verified_until)}.` : ''}</p>
				<a class="sm b6" href="/trust/verification">What the levels mean</a>
			</div>
			<div class="card pad24 col g12"><h3>At a glance</h3>
				<div class="row sp"><span class="muted">Location</span><b>{countryName(s.country)}</b></div>
				<div class="row sp"><span class="muted">Products</span><b>{s.product_count}</b></div>
				{#if s.export_markets.length}<div class="row sp"><span class="muted">Markets</span><b>{s.export_markets.length}</b></div>{/if}
			</div>
		</aside>
	</div>
</div>

<style>
	.idrow {
		padding: 4px 0 18px;
		display: flex;
		gap: 24px;
		align-items: flex-end;
		position: relative;
		z-index: 2;
		flex-wrap: wrap;
	}
	.big {
		width: 88px;
		height: 88px;
		border-radius: 20px;
		font-size: 28px;
		background: #fff;
		border: 3px solid #fff;
		box-shadow: 0 0 0 1px var(--line);
		overflow: hidden;
	}
	.big img {
		width: 100%;
		height: 100%;
		object-fit: cover;
	}
	.savebtn :global(.fav) {
		position: static;
		width: 40px !important;
		height: 40px !important;
	}
	.sp-ph { position: relative; overflow: hidden; }
	.sp-ph > :global(*) { position: relative; z-index: 1; }
	.sp-cov { position: absolute !important; inset: 0; width: 100%; height: 100%; object-fit: cover; opacity: 0.14; z-index: 0 !important; }
	.sp-tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px; margin-top: 6px; }
	.sp-tiles > div { display: flex; align-items: center; gap: 12px; background: #fff; border: 1px solid var(--line); border-radius: 12px; padding: 12px 14px; }
	.sp-tools { margin-bottom: 16px; gap: 12px; align-items: center; }
	.sp-add { width: 300px; height: 38px; }
	.sp-plus { display: grid; place-items: center; width: 24px; height: 24px; border-radius: 6px; border: 0; background: var(--tint); color: var(--brand); flex: none; }
	.sp-plus:disabled { opacity: 0.4; }
	.sp-chip { display: inline-flex; align-items: center; gap: 6px; }
	.sp-chip button { display: grid; place-items: center; border: 0; background: transparent; padding: 0; color: inherit; }
	.pass {
		color: var(--brand);
		font-weight: 600;
		margin: 10px 0;
	}
	.body {
		display: grid;
		grid-template-columns: minmax(0, 1fr) 352px;
		gap: 36px;
		padding: 28px 0 72px;
		align-items: start;
	}
	.grid3 {
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: 16px;
	}
	.ic {
		width: 44px;
		height: 44px;
		border-radius: 12px;
		display: grid;
		place-items: center;
		flex: none;
	}
	.exp {
		opacity: 0.6;
	}
	.tag.d {
		cursor: pointer;
	}
	@media (max-width: 1024px) {
		.body {
			grid-template-columns: 1fr;
		}
	}
	@media (max-width: 640px) {
		.grid3 {
			grid-template-columns: 1fr;
		}
		.idrow {
			padding: 0 8px 14px;
		}
	}
</style>
