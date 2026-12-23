<script lang="ts">
	import StateMessage from '$lib/ui/StateMessage.svelte';
	import Package from 'phosphor-svelte/lib/Package';
	import CaretRight from 'phosphor-svelte/lib/CaretRight';
	import Arrow from '$lib/ui/Arrow.svelte';
	import FileText from 'phosphor-svelte/lib/FileText';
	import ProductCard from '$lib/ui/market/ProductCard.svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	import { leadTime, qty } from '$lib/market/format';
	import { goto } from '$app/navigation';
	import { gate } from '$lib/market/state.svelte';

	let { data } = $props();
	const c = $derived(data.category);
	const m = $derived(c.market_summary);
	const range = (lo: string | null, hi: string | null) => (lo && hi ? (lo === hi ? lo : `${Number(lo).toLocaleString('en-US')}–${Number(hi).toLocaleString('en-US')}`) : null);
	const tiles = $derived(
		m
			? ([
					['Verified exporters', String(m.verified_exporters)],
					['Typical price (USD)', range(m.price_usd[0], m.price_usd[1])],
					['Typical MOQ', m.moq?.low && m.moq.high ? `${range(m.moq.low, m.moq.high)} ${m.moq.unit ?? ''}`.trim() : null],
					['Main ports', m.ports.length ? m.ports.slice(0, 3).join(', ') : null],
					['Typical lead time', leadTime(m.lead_time_days as number[])]
				].filter((t) => t[1]) as Array<[string, string]>)
			: []
	);
	const rfq = () => (data.signedIn ? goto('/rfqs/new') : gate.show('to post an RFQ'));
</script>

<Meta title={`${c.name} suppliers and exporters`} description={`Compare verified ${c.name.toLowerCase()} exporters, current price ranges and shipping terms. Post one RFQ and let them quote.`} />

<section class="band">
	<div class="mesh"><i></i><i></i><i></i></div>
	<div class="wrap">
		<nav class="crumb" aria-label="Breadcrumb"><a href="/">Home</a><CaretRight size={13} aria-hidden="true" /><a href="/catalog">Categories</a>{#if c.parent}<CaretRight size={13} aria-hidden="true" /><a href="/categories/{c.parent.slug}">{c.parent.name}</a>{/if}<CaretRight size={13} aria-hidden="true" /><b>{c.name}</b></nav>
		<div class="col g16">
			<h1>{c.name} exporters and suppliers</h1>
			<p class="muted" style="font-size:17px;max-width:720px">Compare verified exporters, current price ranges and shipping terms. Post one RFQ and let them quote.</p>
			<div class="row g10 wrapf">
				<button class="btn btn-p btn-lg" type="button" onclick={rfq}><FileText size={18} weight="duotone" aria-hidden="true" />Post an RFQ for {c.name.toLowerCase()}</button>
				<a class="btn btn-o btn-lg" href="/catalog/{c.slug}">Browse all listings</a>
			</div>
		</div>
	</div>
</section>

{#if tiles.length}
	<section class="sec" style="padding-bottom:0"><div class="wrap"><div class="tiles">
		{#each tiles as [label, value] (label)}<div class="card pad"><div class="muted xs">{label}</div><b>{value}</b></div>{/each}
	</div></div></section>
{/if}

{#if c.children.length}
	<section class="sec" style="padding-bottom:0"><div class="wrap"><div class="row g8 wrapf">
		{#each c.children as k (k.slug)}<a class="tag lg" href="/categories/{k.slug}">{k.name} <span class="muted">{k.product_count}</span></a>{/each}
	</div></div></section>
{/if}

<section class="sec">
	<div class="wrap">
		<div class="sh"><div><h2>Popular {c.name.toLowerCase()} products</h2></div><a class="more" href="/catalog/{c.slug}">See all{m ? ` ${m.products} products` : ''}<Arrow /></a></div>
		{#if data.popular.length}
			<div class="grid">{#each data.popular as p (p.id)}<ProductCard {p} signedIn={data.signedIn} />{/each}</div>
		{:else}<StateMessage icon={Package} title="No products in this category yet" text="Stores have not published a listing here yet. Post an RFQ and verified exporters can quote for you."><a class="btn btn-p" href="/rfqs/new">Post an RFQ<Arrow /></a></StateMessage>{/if}
	</div>
</section>

<style>
	.tiles {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
		gap: 14px;
	}
	.tiles b {
		display: block;
		font-size: 18px;
		font-weight: 600;
		margin-top: 4px;
	}
	.grid {
		display: grid;
		grid-template-columns: repeat(3, minmax(0, 1fr));
		gap: 20px;
	}
	@media (max-width: 1024px) {
		.grid {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}
	}
	@media (max-width: 640px) {
		.grid {
			grid-template-columns: 1fr;
		}
	}
</style>
