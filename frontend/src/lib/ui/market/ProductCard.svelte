<script lang="ts">
	import SealCheck from 'phosphor-svelte/lib/SealCheck';
	import Handshake from 'phosphor-svelte/lib/Handshake';
	import Package from 'phosphor-svelte/lib/Package';
	import Clock from 'phosphor-svelte/lib/Clock';
	import Boat from 'phosphor-svelte/lib/Boat';
	import MapPin from 'phosphor-svelte/lib/MapPin';
	import Scales from 'phosphor-svelte/lib/Scales';
	import Buildings from 'phosphor-svelte/lib/Buildings';
	import Art from './Art.svelte';
	import Heart from './Heart.svelte';
	import Money from './Money.svelte';
	import { countryName, leadTime, qty } from '$lib/market/format';
	import { goto } from '$app/navigation';
	import { compare, gate } from '$lib/market/state.svelte';
	import type { ProductCardData } from '$lib/market/types';

	let { p, signedIn = false }: { p: ProductCardData; signedIn?: boolean } = $props();
	const href = $derived(`/p/${p.store.slug}/${p.slug}`);
	const lead = $derived(leadTime(p.lead_time_days));
	const price = $derived(p.price);
	function toggleCompare(e: MouseEvent) {
		e.preventDefault();
		e.stopPropagation();
		compare.toggle(p.store.slug, p.store.name);
	}
	function quote(e: MouseEvent) {
		e.preventDefault();
		e.stopPropagation();
		if (!signedIn) gate.show('to request a quotation');
		else void goto('/rfqs/new');
	}
</script>

<a class="pc" {href} data-sveltekit-preload-data="hover">
	<Art image={p.image} alt={p.title} label={p.title}>
		<div class="tags">
			{#if p.store.level >= 2}<span class="tag n"><SealCheck size={13} weight="duotone" aria-hidden="true" />Verified</span>{/if}
			{#if p.price.negotiable}<span class="tag b"><Handshake size={13} weight="duotone" aria-hidden="true" />Negotiable</span>{/if}
		</div>
		<Heart kind="products" id={p.id} label={p.title} />
	</Art>
	<div class="bd">
		<span class="cat">{p.category.name}</span>
		<h3 class="ttl">{p.title}</h3>
		<div class="by"><Buildings size={15} weight="duotone" aria-hidden="true" /><b>{p.store.name}</b><span>·</span>{countryName(p.store.country)}</div>
		<div class="f2">
			<div><Package size={16} weight="duotone" aria-hidden="true" /><span><b>{p.moq ? `${qty(p.moq.qty)} ${p.moq.unit}` : '—'}</b><small>Min. order</small></span></div>
			<div><Clock size={16} weight="duotone" aria-hidden="true" /><span><b>{lead ?? '—'}</b><small>Lead time</small></span></div>
			<div><Boat size={16} weight="duotone" aria-hidden="true" /><span><b>{p.incoterm ?? '—'}</b><small>Incoterm</small></span></div>
			<div><MapPin size={16} weight="duotone" aria-hidden="true" /><span><b>{p.loading_port ?? '—'}</b><small>Loading port</small></span></div>
		</div>
		<div class="pl">Price{p.incoterm ? ` (${p.incoterm})` : ''}</div>
		<div class="pr"><Money price={price} unit={price.unit ?? p.moq?.unit ?? null} /></div>
		<div class="act">
			<button type="button" class="btn btn-o" onclick={quote}>Request quote</button>
				<button type="button" class="ibtn cmp" class:on={compare.has(p.store.slug)} aria-pressed={compare.has(p.store.slug)} aria-label="Compare {p.store.name}" title="Compare this supplier" onclick={toggleCompare}>
					<Scales size={18} weight={compare.has(p.store.slug) ? 'fill' : 'duotone'} aria-hidden="true" />
				</button>
		</div>
	</div>
</a>

<style>
	.cmp {
		width: 36px;
		height: 36px;
		cursor: pointer;
		color: var(--muted);
		transition: background-color 0.18s ease, color 0.18s ease, border-color 0.18s ease;
	}
	.cmp:hover {
		color: var(--brand);
	}
	.cmp.on {
		background: var(--tint);
		border-color: var(--brand);
		color: var(--brand);
	}
</style>
