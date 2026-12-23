<script lang="ts">
	import StateMessage from '$lib/ui/StateMessage.svelte';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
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
			if (data.filters.q) q.set('q', data.filters.q);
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
	<nav class="crumb" aria-label="Breadcrumb"><a href="/">Home</a><CaretRight size={13} aria-hidden="true" /><a href="/stores">Stores</a><CaretRight size={13} aria-hidden="true" /><b>{s.name}</b></nav>

	<div class="cover">
		{#if s.cover}<img src={s.cover} alt="" />{:else}<div class="mesh"><i></i><i></i><i></i></div>{/if}
		<div class="row g8 covbtn"><button class="btn btn-o btn-sm" style="background:#fff" type="button" onclick={share}><ShareNetwork size={16} weight="duotone" aria-hidden="true" />Share</button></div>
	</div>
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
			<span class="savebtn"><Heart kind="stores" id={s.slug} label={s.name} /></span>
			<button class="btn btn-o" type="button" onclick={() => ask('Chat', 'to chat with this store')}><ChatCircle size={18} weight="duotone" aria-hidden="true" />Chat</button>
			<button class="btn btn-p" type="button" onclick={() => ask('Sending an RFQ', 'to send an RFQ')}><FileText size={18} weight="duotone" aria-hidden="true" />Send RFQ</button>
		</div>
	</div>

	{#if tiles.length}
		<div class="card trust">
			{#each tiles as [Icon, tone, label, value, note] (label)}
				<div><span class="avatar {tone}" style="width:44px;height:44px"><Icon size={20} weight="duotone" aria-hidden="true" /></span><span><div class="muted xs">{label}</div><b style="font-size:20px;font-weight:600">{value}</b> <span class="muted xs">· {note}</span></span></div>
			{/each}
		</div>
	{/if}
	<a class="row g10 sm pass" href="/s/{s.slug}/passport"><SealCheck size={18} weight="duotone" aria-hidden="true" />View the deal passport: delivery record, disputes and reviews from completed deals<Arrow /></a>

	<div class="stab" role="tablist">
		<div class="in">
			{#each TABS as [id, label] (id)}<a class="t" class:on={data.tab === id} role="tab" aria-selected={data.tab === id} href="?tab={id}" onclick={(e) => { e.preventDefault(); go({ tab: id === 'products' ? '' : id }); }}>{label}{#if id === 'reviews' && s.review_count}<span class="tag">{s.review_count}</span>{/if}</a>{/each}
			<span class="grow"></span>
			<button class="btn btn-p btn-sm" type="button" onclick={() => ask('Sending an RFQ', 'to send an RFQ')}>Send RFQ to this store</button>
		</div>
	</div>

	<div class="body">
		<div class="col g24" style="min-width:0">
			{#if data.tab === 'products'}
				<section>
					<div class="row sp wrapf" style="margin-bottom:16px;gap:12px"><h2 style="font-size:22px">Products <span class="muted" style="font-weight:500;font-size:16px">{s.product_count}</span></h2>
						<div class="row g10"><div class="inp" style="width:220px;height:38px"><MagnifyingGlass size={16} aria-hidden="true" /><input type="search" placeholder="Search in this store" aria-label="Search in this store" bind:value={text} oninput={typed} maxlength="80" /></div>
							<span class="inp sel" style="width:170px;height:38px"><select aria-label="Sort" value={data.filters.sort} onchange={(e) => go({ sort: e.currentTarget.value })}><option value="">Newest</option><option value="price_asc">Price, low to high</option><option value="price_desc">Price, high to low</option><option value="moq_asc">Minimum order</option></select></span></div></div>
					{#if groups.length > 1}
						<div class="row g8 wrapf" style="margin-bottom:16px">
							<button type="button" class="tag lg {data.filters.group === '' ? 'd' : ''}" onclick={() => go({ group: '' })}>All ({s.product_count})</button>
							{#each groups as g (g.slug)}<button type="button" class="tag lg {data.filters.group === g.slug ? 'd' : ''}" onclick={() => go({ group: g.slug })}>{g.name} ({g.count})</button>{/each}
						</div>
					{/if}
					{#if items.length}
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
							<div class="card row g12 pad" class:exp={expired(c.valid_to)}><span class="t-v ic"><Certificate size={22} weight="duotone" aria-hidden="true" /></span><span class="grow"><b>{c.name}</b><div class="muted sm">{expired(c.valid_to) ? 'Expired' : 'Valid to'} {month(c.valid_to)}</div></span>{#if expired(c.valid_to)}<span class="tag">Expired</span>{:else if c.checked}<span class="tag n"><SealCheck size={13} aria-hidden="true" />Checked</span>{/if}</div>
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
	.cover {
		position: relative;
		height: 200px;
		border-radius: 16px;
		overflow: hidden;
		background: linear-gradient(135deg, var(--tint-l), var(--s2));
	}
	.cover img {
		width: 100%;
		height: 100%;
		object-fit: cover;
	}
	.covbtn {
		position: absolute;
		right: 14px;
		top: 14px;
		z-index: 2;
	}
	.idrow {
		margin-top: -40px;
		padding: 0 24px 18px;
		display: flex;
		gap: 24px;
		align-items: flex-end;
		position: relative;
		z-index: 2;
		flex-wrap: wrap;
	}
	.big {
		width: 96px;
		height: 96px;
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
