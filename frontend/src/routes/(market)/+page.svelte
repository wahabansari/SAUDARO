<script lang="ts">
	import ArrowRight from 'phosphor-svelte/lib/ArrowRight';
	import FileText from 'phosphor-svelte/lib/FileText';
	import SealCheck from 'phosphor-svelte/lib/SealCheck';
	import ChatsCircle from 'phosphor-svelte/lib/ChatsCircle';
	import Gift from 'phosphor-svelte/lib/Gift';
	import ShieldCheck from 'phosphor-svelte/lib/ShieldCheck';
	import Package from 'phosphor-svelte/lib/Package';
	import ArrowsLeftRight from 'phosphor-svelte/lib/ArrowsLeftRight';
	import CaretLeft from 'phosphor-svelte/lib/CaretLeft';
	import CaretRight from 'phosphor-svelte/lib/CaretRight';
	import ProductCard from '$lib/ui/market/ProductCard.svelte';
	import { gate } from '$lib/market/state.svelte';
	import Meta from '$lib/ui/market/Meta.svelte';

	let { data } = $props();
	const home = $derived(data.home);
	const tones = ['t-b', 't-v', 't-g', 't-a', 't-r', 't-c'];
	const stats = $derived(
		home
			? ([
					[home.totals.stores, 'Stores on Saudaro'],
					[home.totals.countries, 'Countries trading'],
					[home.totals.open_rfqs, 'Open RFQs today'],
					[home.totals.median_first_quote_hours !== null && home.totals.median_first_quote_hours !== undefined ? Math.round(home.totals.median_first_quote_hours / 24 * 10) / 10 : null, 'Days to first quote, median']
				] as Array<[number | null | undefined, string]>).filter(([v]) => v !== null && v !== undefined)
			: []
	);
	let row: HTMLElement | undefined = $state();
	const slide = (dir: number) => row?.scrollBy({ left: dir * (row.clientWidth * 0.8), behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
	function rfq(e: MouseEvent) {
		e.preventDefault();
		gate.show('to post an RFQ');
	}
</script>

<Meta title="Source from verified exporters" description="Find products from document-checked exporters, compare real quotations and follow every deal on Saudaro." />

<section class="hero">
	<div class="mesh"><i></i><i></i><i></i></div>
	<div class="wrap hero-grid">
		<div class="col g24">
			<div><span class="tag b"><Gift size={14} weight="duotone" aria-hidden="true" />Free to post RFQs</span></div>
			<h1 class="h1">Source from verified exporters. <span class="grad-t">Negotiate in one thread.</span></h1>
			<p class="muted lead">Saudaro connects importers with exporters who show their documents up front, so you compare real quotations instead of chasing emails.</p>
			<div class="row g12 wrapf">
				<a class="btn btn-p btn-lg" href="/rfqs/new" onclick={rfq}><FileText size={18} weight="duotone" aria-hidden="true" />Post an RFQ</a>
				<a class="btn btn-o btn-lg" href="/stores" style="background:#fff"><SealCheck size={18} weight="duotone" aria-hidden="true" />Browse verified stores</a>
			</div>
			<div class="row g24 wrapf sm">
				<span class="row g8"><ShieldCheck size={16} weight="duotone" aria-hidden="true" />Free for buyers</span>
				<span class="row g8"><SealCheck size={16} weight="duotone" aria-hidden="true" />Documents reviewed</span>
				<span class="row g8"><ChatsCircle size={16} weight="duotone" aria-hidden="true" />One negotiation thread</span>
			</div>
		</div>
		<div class="illus" aria-label="Illustration: an example of a request and its quotes">
			<div class="card fl col g12 c1">
				<div class="row sp"><span class="row g8 b6"><FileText size={16} weight="duotone" aria-hidden="true" />New RFQ</span><span class="tag">Example</span></div>
				<b style="font-size:17px">Basmati rice 1121, 100 MT</b>
				<div class="row g6 wrapf"><span class="tag b">CIF Jebel Ali</span><span class="tag">L/C at sight</span><span class="tag">Halal</span></div>
			</div>
			<div class="card fl2 col g10 c2">
				<div class="row sp"><span class="row g8 b6"><ArrowsLeftRight size={16} weight="duotone" aria-hidden="true" />Counter-offer</span><span class="xs muted">Example</span></div>
				<div class="row sp" style="align-items:flex-end"><span class="muted sm">A verified store</span><span style="font:700 26px var(--f)">USD 905<small class="muted" style="font-size:12px;font-weight:500"> / MT</small></span></div>
			</div>
			<div class="card fl2 c3 row g10"><span style="color:var(--ok);display:flex"><SealCheck size={24} weight="duotone" aria-hidden="true" /></span><span><b class="sm">Verified store</b><div class="xs muted">Documents reviewed</div></span></div>
		</div>
	</div>
</section>

{#if home?.categories.length}
	<section class="mq" aria-hidden="true">
		<div class="tr">
			{#each [...home.categories, ...home.categories] as c, i (i)}<span><Package size={16} weight="duotone" aria-hidden="true" />{c.name}</span>{/each}
		</div>
	</section>
{/if}

{#if stats.length}
	<section class="sec" style="padding:48px 0">
		<div class="wrap numbers" style="--n:{stats.length}">
			{#each stats as [value, label] (label)}
				<div class="col g6"><b class="grad-t big">{value?.toLocaleString('en-US')}</b><span class="muted">{label}</span></div>
			{/each}
		</div>
	</section>
{/if}

{#if home}
	<section class="sec">
		<div class="wrap">
			<div class="sh"><div><h2>Browse by category</h2><p>Start from what you source most often.</p></div><a class="more" href="/catalog">All listings<ArrowRight size={16} aria-hidden="true" /></a></div>
			{#if home.categories.length}
				<div class="grid4">
					{#each home.categories.slice(0, 8) as c, i (c.slug)}
						<a class="card lift row g16 tile" href="/catalog/{c.slug}">
							<span class={tones[i % tones.length]} style="width:52px;height:52px;border-radius:14px;display:flex;align-items:center;justify-content:center"><Package size={24} weight="duotone" aria-hidden="true" /></span>
							<span class="grow"><b style="font-size:16px">{c.name}</b><div class="muted sm">{c.product_count.toLocaleString('en-US')} listings</div></span>
							<span class="muted"><ArrowRight size={16} aria-hidden="true" /></span>
						</a>
					{/each}
				</div>
			{:else}
				<p class="muted">Categories are loading slowly. <a href="/">Try again</a>.</p>
			{/if}
		</div>
	</section>

	{#if home.featured.length}
		<section class="sec alt">
			<div class="wrap">
				<div class="sh">
					<div><h2>Featured listings</h2><p>Ready-to-quote products from verified stores.</p></div>
					<div class="row g12">
						<a class="more" href="/catalog">View marketplace<ArrowRight size={16} aria-hidden="true" /></a>
						<button class="ibtn" type="button" aria-label="Previous" onclick={() => slide(-1)}><CaretLeft size={16} aria-hidden="true" /></button>
						<button class="ibtn" type="button" aria-label="Next" onclick={() => slide(1)}><CaretRight size={16} aria-hidden="true" /></button>
					</div>
				</div>
				<div class="rail" bind:this={row} tabindex="-1">
					{#each home.featured as p (p.id)}<div class="snap"><ProductCard {p} signedIn={data.signedIn ?? false} /></div>{/each}
				</div>
			</div>
		</section>
	{/if}
{:else}
	<section class="sec"><div class="wrap"><div class="card pad24 col g12" style="align-items:flex-start"><b>We could not load the marketplace right now.</b><a class="btn btn-o" href="/">Try again</a></div></div></section>
{/if}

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
		height: 340px;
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
		top: 150px;
		width: 310px;
	}
	.c3 {
		left: 0;
		bottom: 0;
		padding: 12px 16px;
	}
	.numbers {
		display: grid;
		grid-template-columns: repeat(var(--n), minmax(0, 1fr));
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
	.tile {
		padding: 18px;
		color: var(--ink);
	}
	.tile:hover {
		text-decoration: none;
	}
	.rail {
		display: flex;
		gap: 16px;
		overflow-x: auto;
		scroll-snap-type: x mandatory;
		padding-bottom: 8px;
		scrollbar-width: thin;
	}
	.snap {
		flex: 0 0 calc((100% - 48px) / 4);
		min-width: 250px;
		scroll-snap-align: start;
		display: flex;
	}
	.snap :global(.pc) {
		width: 100%;
	}
	@media (max-width: 1024px) {
		.hero-grid {
			grid-template-columns: 1fr;
		}
		.illus {
			display: none;
		}
		.grid4 {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}
		.numbers {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}
	}
	@media (max-width: 560px) {
		.grid4 {
			grid-template-columns: 1fr;
		}
		.hero-grid {
			padding-top: 40px;
			padding-bottom: 48px;
		}
	}
</style>
