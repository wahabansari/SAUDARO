<script lang="ts">
	import FileText from 'phosphor-svelte/lib/FileText';
	import SealCheck from 'phosphor-svelte/lib/SealCheck';
	import ChatsCircle from 'phosphor-svelte/lib/ChatsCircle';
	import Gift from 'phosphor-svelte/lib/Gift';
	import ShieldCheck from 'phosphor-svelte/lib/ShieldCheck';
	import ArrowsLeftRight from 'phosphor-svelte/lib/ArrowsLeftRight';
	import CaretLeft from 'phosphor-svelte/lib/CaretLeft';
	import CaretRight from 'phosphor-svelte/lib/CaretRight';
	import Truck from 'phosphor-svelte/lib/Truck';
	import MapPin from 'phosphor-svelte/lib/MapPin';
	import Clock from 'phosphor-svelte/lib/Clock';
	import Storefront from 'phosphor-svelte/lib/Storefront';
	import Tray from 'phosphor-svelte/lib/Tray';
	import Package from 'phosphor-svelte/lib/Package';
	import Handshake from 'phosphor-svelte/lib/Handshake';
	import MagnifyingGlass from 'phosphor-svelte/lib/MagnifyingGlass';
	import Rocket from 'phosphor-svelte/lib/Rocket';
	import Buildings from 'phosphor-svelte/lib/Buildings';
	import ProductCard from '$lib/ui/market/ProductCard.svelte';
	import StoreCard from '$lib/ui/market/StoreCard.svelte';
	import Arrow from '$lib/ui/Arrow.svelte';
	import Async from '$lib/ui/Async.svelte';
	import Carousel, { type CarouselControls } from '$lib/ui/Carousel.svelte';
	import { gate } from '$lib/market/state.svelte';
	import { categoryIcon } from '$lib/market/category-icon';
	import { countryOf, fmtQty } from '$lib/rfq/format';
	import Meta from '$lib/ui/market/Meta.svelte';

	let { data } = $props();
	const tones = ['t-b', 't-v', 't-g', 't-a', 't-r', 't-c'];
	let controls = $state<CarouselControls>({ prev: () => {}, next: () => {}, canPrev: false, canNext: true });
	const STEPS: Array<[typeof FileText, string, string]> = [
		[FileText, 'Post an RFQ', 'Describe product, quantity, Incoterm and destination. About three minutes.'],
		[Handshake, 'Compare quotes', 'Verified exporters reply with price, terms and sample documents.'],
		[ArrowsLeftRight, 'Negotiate', 'Counter-offer in one thread. Every price change stays on record.'],
		[Truck, 'Track delivery', 'Follow production, inspection, shipping and documents to arrival.']
	];

	function rfq(e: MouseEvent) {
		if (data.signedIn) return;
		e.preventDefault();
		gate.show('to post an RFQ');
	}
	function closes(iso: string | null): string {
		if (!iso) return 'Open';
		const days = Math.ceil((new Date(iso).getTime() - Date.now()) / 86_400_000);
		return days <= 0 ? 'Closes today' : `Closes in ${days} day${days === 1 ? '' : 's'}`;
	}
	const days = (h: number) => Math.round((h / 24) * 10) / 10;
</script>

<Meta title="Source from verified exporters" description="Find products from document-checked exporters, compare real quotations and follow every deal on Saudaro." />

<section class="hero">
	<div class="mesh"><i></i><i></i><i></i></div>
	<div class="wrap hero-grid">
		<div class="col g24">
			<div><span class="tag b"><Gift size={13} weight="duotone" aria-hidden="true" />Free to post RFQs</span></div>
			<h1 class="h1">Source from verified exporters. <span class="grad-t">Negotiate in one thread.</span></h1>
			<p class="muted lead">Saudaro connects importers with exporters who show their documents up front, so you compare real quotations instead of chasing emails.</p>
			<div class="row g12 wrapf">
				<a class="btn btn-p btn-lg" href="/rfqs/new" onclick={rfq}><FileText size={20} weight="duotone" aria-hidden="true" />Post an RFQ<Arrow size={14} /></a>
				<a class="btn btn-o btn-lg" href="/stores" style="background:#fff"><SealCheck size={20} weight="duotone" aria-hidden="true" />Browse verified stores<Arrow size={14} /></a>
			</div>
			<div class="row g24 wrapf sm">
				<span class="row g8"><ShieldCheck size={20} weight="duotone" aria-hidden="true" />Free for buyers</span>
				<span class="row g8"><SealCheck size={20} weight="duotone" aria-hidden="true" />Documents reviewed</span>
				<span class="row g8"><ChatsCircle size={20} weight="duotone" aria-hidden="true" />One negotiation thread</span>
			</div>
		</div>
		<div class="illus" aria-label="Illustration: an example of a request, an offer and a shipment">
			<div class="card fl col g12 c1">
				<div class="row sp"><span class="row g8 b6"><FileText size={18} weight="duotone" aria-hidden="true" />New RFQ</span><span class="tag n"><span class="dot"></span>Live</span></div>
				<b style="font-size:17px">Basmati rice 1121, 100 MT</b>
				<div class="row g6 wrapf"><span class="tag b">CIF Jebel Ali</span><span class="tag">L/C at sight</span><span class="tag">Halal</span></div>
				<div class="row sp"><span class="row" style="gap:0">{#each ['AN', 'PG', 'KR'] as a, i (a)}<span class="avatar round av" style="margin-left:{i ? -8 : 0}px">{a}</span>{/each}<span class="muted xs" style="margin-left:8px">+6</span></span><span class="xs b6">9 quotes</span></div>
			</div>
			<div class="card fl2 col g10 c2">
				<div class="row sp"><span class="row g8 b6"><ArrowsLeftRight size={18} weight="duotone" aria-hidden="true" />Counter-offer</span><span class="xs muted">14 min ago</span></div>
				<div class="row sp" style="align-items:flex-end"><span class="muted sm">Al Noor Rice Mills</span><span style="font:700 26px var(--f)">USD 905<small class="muted" style="font-size:12px;font-weight:500"> / MT</small></span></div>
				<div class="row g8"><span class="btn btn-p btn-sm" style="flex:1">Accept</span><span class="btn btn-o btn-sm" style="flex:1">Counter</span></div>
			</div>
			<div class="card fl3 col g12 c3">
				<div class="row sp"><span class="row g8 b6"><Truck size={18} weight="duotone" aria-hidden="true" />Shipment ORD-0192</span><span class="tag w">In transit</span></div>
				<div class="row sp xs"><b>Karachi</b><span class="muted">6 of 9 days</span><b>Jebel Ali</b></div>
				<div class="trk"><div class="bar"></div></div>
			</div>
			<div class="card fl2 c4 row g10"><span style="color:var(--ok);display:flex"><SealCheck size={26} weight="duotone" aria-hidden="true" /></span><span><b class="sm">Verified store</b><div class="xs muted">Documents reviewed</div></span></div>
		</div>
	</div>
</section>

{#await data.home then home}
	{#if home?.categories.length}
		<section class="mq" aria-hidden="true">
			<div class="tr">
				{#each [...home.categories, ...home.categories] as c, i (i)}{@const I = categoryIcon(c.name)}<span><I size={20} weight="duotone" aria-hidden="true" />{c.name}</span>{/each}
			</div>
		</section>
	{/if}
{/await}

<section class="sec" style="padding:48px 0">
	<div class="wrap">
		<Async promise={data.home.then((h) => (h && h.totals ? h : null))} kind="tiles" count={4} what="the marketplace figures" emptyIcon={Tray} emptyTitle="No figures yet" emptyText="Totals appear here once stores start trading." isEmpty={() => false}>
			{#snippet children(home)}
				{@const t = home.totals}
				<div class="numbers">
					<div class="col g6"><b class="grad-t big">{(t.stores ?? 0).toLocaleString('en-US')}</b><span class="muted">Verified stores</span></div>
					<div class="col g6"><b class="grad-t big">{(t.countries ?? 0).toLocaleString('en-US')}</b><span class="muted">Countries buying</span></div>
					<div class="col g6"><b class="grad-t big">{(t.open_rfqs ?? 0).toLocaleString('en-US')}</b><span class="muted">Open RFQs today</span></div>
					<div class="col g6"><b class="grad-t big">{t.median_first_quote_hours != null ? `${days(t.median_first_quote_hours)} days` : '–'}</b><span class="muted">Median time to first quote</span></div>
				</div>
			{/snippet}
		</Async>
	</div>
</section>

<section class="sec">
	<div class="wrap">
		<div class="sh"><div><h2>Browse by category</h2><p>Start from what you source most often.</p></div><a class="more" href="/catalog">All categories<Arrow /></a></div>
		<Async promise={data.home.then((h) => h?.categories ?? null)} kind="tiles" count={8} what="categories" emptyIcon={Package} emptyTitle="No categories yet" emptyText="Product categories will be listed here as soon as stores publish their first products.">
			{#snippet children(cats)}
				<div class="grid4">
					{#each cats.slice(0, 8) as c, i (c.slug)}
						{@const I = categoryIcon(c.name)}
						<a class="card lift row g16 tile rv" href="/catalog/{c.slug}">
							<span class={tones[i % tones.length]} style="width:52px;height:52px;border-radius:14px;display:flex;align-items:center;justify-content:center"><I size={26} weight="duotone" aria-hidden="true" /></span>
							<span class="grow"><b style="font-size:16px">{c.name}</b><div class="muted sm">{c.product_count.toLocaleString('en-US')} listings</div></span>
							<span class="muted"><Arrow size={14} /></span>
						</a>
					{/each}
				</div>
			{/snippet}
		</Async>
	</div>
</section>

<section class="sec alt">
	<div class="wrap">
		<div class="sh">
			<div><h2>Featured listings</h2><p>Ready-to-quote products from verified stores.</p></div>
			<div class="row g12">
				<a class="more" href="/catalog">View marketplace<Arrow /></a>
				<button class="ibtn" type="button" aria-label="Previous listings" disabled={!controls.canPrev} onclick={() => controls.prev()}><CaretLeft size={16} aria-hidden="true" /></button>
				<button class="ibtn" type="button" aria-label="Next listings" disabled={!controls.canNext} onclick={() => controls.next()}><CaretRight size={16} aria-hidden="true" /></button>
			</div>
		</div>
		<Async promise={data.home.then((h) => h?.featured ?? null)} kind="cards" count={4} what="featured listings" emptyIcon={Storefront} emptyTitle="No featured listings yet" emptyText="Listings from verified stores will be shown here once they are published.">
			{#snippet children(items)}
				<Carousel bind:controls label="Featured listings">
					{#each items as p (p.id)}<div class="slide"><ProductCard {p} signedIn={data.signedIn ?? false} /></div>{/each}
				</Carousel>
			{/snippet}
		</Async>
	</div>
</section>

<section class="sec">
	<div class="wrap">
		<div class="sh"><div><h2>Buyers are asking for</h2><p>Open requests you can quote on today.</p></div><a class="more" href="/board">RFQ board<Arrow /></a></div>
		<Async promise={data.board.then((b) => b?.items.slice(0, 6) ?? null)} kind="cards" count={3} what="open requests" emptyIcon={Tray} emptyTitle="No open requests right now" emptyText="New buying requests appear here as soon as importers post them. Check back soon, or post one yourself.">
			{#snippet children(items)}
				<div class="grid3">
					{#each items as r (r.number)}
						<a class="card lift col g14 rfqc rv" href="/board/{r.number}">
							<div class="row sp">{#if r.incoterm}<span class="tag b">{r.incoterm}</span>{:else}<span></span>{/if}<span class="tag w"><Clock size={13} weight="duotone" aria-hidden="true" />{closes(r.quotes_due_at)}</span></div>
							<div><h3 style="font-size:18px;line-height:1.3">{r.product_name}</h3><div class="muted sm" style="margin-top:4px">{fmtQty(r.quantity, r.unit)}{r.category ? ` · ${r.category.name}` : ''}</div></div>
							{#if r.dest_country}<div class="row g8 sm"><MapPin size={18} weight="duotone" aria-hidden="true" />{r.dest_port ? `${r.dest_port}, ` : ''}{countryOf(r.dest_country)}</div>{/if}
							<div class="row sp" style="padding-top:14px;border-top:1px solid var(--line)"><span class="sm muted">{r.quote_count} {r.quote_count === 1 ? 'quote' : 'quotes'}</span><span class="btn btn-o btn-sm">Send quote<Arrow /></span></div>
						</a>
					{/each}
				</div>
			{/snippet}
		</Async>
	</div>
</section>

<section class="sec s1">
	<div class="wrap">
		<div class="sh"><div><h2>Verified stores</h2><p>Each store shows its documents, capacity and response record.</p></div><a class="more" href="/stores">All stores<Arrow /></a></div>
		<Async promise={data.stores.then((s) => s?.items.slice(0, 3) ?? null)} kind="stores" count={3} what="verified stores" emptyIcon={Buildings} emptyTitle="No stores to show yet" emptyText="Verified stores will be listed here once they open and publish their first products.">
			{#snippet children(items)}
				<div class="grid3">{#each items as s (s.slug)}<div class="rv sgrid"><StoreCard {s} /></div>{/each}</div>
			{/snippet}
		</Async>
	</div>
</section>

<section class="sec dark">
	<div class="mesh dk"><i></i><i></i><i></i></div>
	<div class="wrap">
		<div class="sh"><div><h2>How a deal works</h2><p>From request to delivery, without leaving the thread.</p></div></div>
		<div class="grid4">
			{#each STEPS as [Icon, title, text], i (title)}
				<div class="card pad24 col g12 lift">
					<div class="row sp"><span class="step-ic"><Icon size={24} weight="duotone" aria-hidden="true" /></span><b class="step-n">0{i + 1}</b></div>
					<h3>{title}</h3>
					<p class="muted">{text}</p>
				</div>
			{/each}
		</div>
	</div>
</section>

<section class="sec">
	<div class="wrap">
		<div class="ctab">
			<div class="mesh"><i></i><i></i><i></i></div>
			<div class="sh" style="margin-bottom:24px"><div><h2>Ready to trade?</h2><p>Create one free business account and use it to buy, sell or both.</p></div></div>
			<div class="grid2">
				<div class="card pad24 col g12 lift" style="background:rgba(255,255,255,.85)">
					<span class="t-b cta-ic"><MagnifyingGlass size={26} weight="duotone" aria-hidden="true" /></span>
					<h3 style="font-size:20px">Importing? Post one RFQ and receive comparable quotations. Free for buyers.</h3>
					<div><a class="btn btn-p" href="/rfqs/new" onclick={rfq}>Post an RFQ<Arrow size={13} /></a></div>
				</div>
				<div class="card pad24 col g12 lift" style="background:rgba(255,255,255,.85)">
					<span class="t-v cta-ic"><Rocket size={26} weight="duotone" aria-hidden="true" /></span>
					<h3 style="font-size:20px">Exporting? Open a store, upload certificates once and reach buyers who are already asking.</h3>
					<div><a class="btn btn-o" href="/sell">Become a seller<Arrow size={13} /></a></div>
				</div>
			</div>
		</div>
	</div>
</section>

<style>
	.hero-grid {
		display: grid;
		grid-template-columns: minmax(0, 6fr) minmax(0, 5fr);
		gap: 40px;
		align-items: center;
		padding-top: 72px;
		padding-bottom: 80px;
	}
	.h1 {
		font-size: clamp(36px, 5vw, 60px);
		line-height: 1.04;
		font-weight: 700;
		letter-spacing: -0.03em;
	}
	.lead {
		font-size: 18px;
		max-width: 540px;
	}
	.illus {
		position: relative;
		height: 440px;
	}
	.illus .card {
		position: absolute;
		padding: 18px;
		box-shadow: 0 30px 60px -30px #0b1b3a66;
	}
	.c1 {
		left: 0;
		top: 0;
		width: 330px;
	}
	.c2 {
		right: 0;
		top: 178px;
		width: 310px;
	}
	.c3 {
		left: 0;
		bottom: 20px;
		width: 330px;
	}
	.c4 {
		right: 0;
		bottom: 44px;
		padding: 12px 16px;
		box-shadow: 0 20px 40px -24px #0b1b3a66;
	}
	.av {
		width: 30px;
		height: 30px;
		font-size: 11px;
		border: 2px solid #fff;
		background: #e3eeff;
	}
	.trk {
		height: 8px;
		border-radius: 99px;
		background: #e3eeff;
		overflow: hidden;
	}
	.trk .bar {
		height: 100%;
		width: 66%;
		background: linear-gradient(90deg, #6c9be8, var(--brand));
		border-radius: 99px;
	}
	.numbers {
		display: grid;
		grid-template-columns: repeat(4, minmax(0, 1fr));
		gap: 24px;
	}
	.big {
		font: 700 40px var(--f);
		letter-spacing: -0.02em;
	}
	.grid4 {
		display: grid;
		grid-template-columns: repeat(4, minmax(0, 1fr));
		gap: 16px;
	}
	.grid3 {
		display: grid;
		grid-template-columns: repeat(3, minmax(0, 1fr));
		gap: 16px;
	}
	.grid2 {
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: 16px;
	}
	.tile,
	.rfqc {
		padding: 18px;
		color: var(--ink);
	}
	.rfqc {
		padding: 20px;
	}
	.tile:hover,
	.rfqc:hover {
		text-decoration: none;
		color: var(--ink);
	}
	.step-ic,
	.cta-ic {
		width: 48px;
		height: 48px;
		border-radius: 14px;
		display: flex;
		align-items: center;
		justify-content: center;
	}
	.step-ic {
		background: rgba(255, 255, 255, 0.12);
		color: #fff;
	}
	.sgrid {
		display: grid;
	}
	.step-n {
		font: 600 14px var(--f);
		color: rgba(255, 255, 255, 0.5);
	}
	@media (max-width: 1024px) {
		.hero-grid {
			grid-template-columns: 1fr;
		}
		.illus {
			display: none;
		}
		.grid4,
		.numbers {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}
		.grid3 {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}
	}
	@media (max-width: 640px) {
		.grid4,
		.grid3,
		.grid2,
		.numbers {
			grid-template-columns: 1fr;
		}
		.hero-grid {
			padding-top: 40px;
			padding-bottom: 48px;
		}
		.big {
			font-size: 32px;
		}
	}
</style>
