<script lang="ts">
	import SealCheck from 'phosphor-svelte/lib/SealCheck';
	import Handshake from 'phosphor-svelte/lib/Handshake';
	import Package from 'phosphor-svelte/lib/Package';
	import Clock from 'phosphor-svelte/lib/Clock';
	import Boat from 'phosphor-svelte/lib/Boat';
	import MapPin from 'phosphor-svelte/lib/MapPin';
	import Buildings from 'phosphor-svelte/lib/Buildings';
	import Art from './Art.svelte';
	import Heart from './Heart.svelte';
	import Money from './Money.svelte';
	import { countryName, leadTime, qty } from '$lib/market/format';
	import { goto } from '$app/navigation';
	import { compare, gate } from '$lib/market/state.svelte';
	import type { ProductCardData } from '$lib/market/types';

	let { p, signedIn = false, selectable = false }: { p: ProductCardData; signedIn?: boolean; selectable?: boolean } = $props();
	const href = $derived(`/p/${p.store.slug}/${p.slug}`);
	const lead = $derived(leadTime(p.lead_time_days));
	const price = $derived(p.price);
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
			{#if selectable}
				<label class="ibtn cmp" title="Compare this store" onclick={(e) => e.stopPropagation()}>
					<input
						type="checkbox"
						class="sr-only"
						checked={compare.has(p.store.slug)}
						onchange={() => compare.toggle(p.store.slug, p.store.name)}
						aria-label="Compare {p.store.name}"
					/>
					<span class="cbx" class:on={compare.has(p.store.slug)} aria-hidden="true">✓</span>
				</label>
			{/if}
		</div>
	</div>
</a>

<style>
	.cmp {
		width: 36px;
		height: 36px;
		cursor: pointer;
	}
	.cbx {
		width: 18px;
		height: 18px;
		border-radius: 5px;
		border: 1.5px solid var(--line2);
		display: grid;
		place-items: center;
		font-size: 12px;
		color: transparent;
		transition: all var(--t-fast);
	}
	.cbx.on {
		background: var(--brand);
		border-color: var(--brand);
		color: #fff;
	}
	.cmp:focus-within {
		outline: 2px solid var(--brand);
		outline-offset: 2px;
	}
</style>
