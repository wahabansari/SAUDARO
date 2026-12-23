<script lang="ts">
	import MapPin from 'phosphor-svelte/lib/MapPin';
	import VerifiedBadge from './VerifiedBadge.svelte';
	import Heart from './Heart.svelte';
	import { countryName, initials, percent } from '$lib/market/format';
	import type { StoreCardData } from '$lib/market/types';
	let { s }: { s: StoreCardData } = $props();
	const resp = $derived(percent(s.response_rate));
	const ontime = $derived(percent(s.on_time_rate));
</script>

<a class="card sc lift col" href="/s/{s.slug}" data-sveltekit-preload-data="hover">
	<div class="cover" aria-hidden="true"></div>
	<div class="col g12 body">
		<div class="row sp" style="align-items:flex-start">
			<span class="avatar badge">{#if s.logo}<img src={s.logo} alt="" />{:else}{initials(s.name)}{/if}</span>
			<span style="position:relative"><Heart kind="stores" id={s.slug} label={s.name} /></span>
		</div>
		<div>
			<h3 style="font-size:16px">{s.name}</h3>
			<div class="row g6 sm muted" style="margin-top:2px"><MapPin size={14} weight="duotone" aria-hidden="true" />{s.city ? `${s.city}, ` : ''}{countryName(s.country)}</div>
		</div>
		<div class="row g8 wrapf"><VerifiedBadge level={s.level} />{#if s.years_on_saudaro > 0}<span class="tag">{s.years_on_saudaro} yr on Saudaro</span>{/if}</div>
		{#if s.main_products}<p class="sm muted clamp">{s.main_products}</p>{/if}
		{#if resp || ontime}
			<div class="row g20 sm" style="padding-top:12px;border-top:1px solid var(--line)">
				{#if resp}<span><b>{resp}</b> <span class="muted">response</span></span>{/if}
				{#if ontime}<span><b>{ontime}</b> <span class="muted">on time</span></span>{/if}
			</div>
		{/if}
	</div>
</a>

<style>
	.sc {
		overflow: hidden;
		color: var(--ink);
	}
	.sc:hover {
		text-decoration: none;
		color: var(--ink);
	}
	.cover {
		height: 84px;
		background: linear-gradient(135deg, var(--tint-l), var(--s2));
	}
	.body {
		padding: 0 18px 18px;
	}
	.badge {
		position: relative;
		z-index: 1;
		width: 52px;
		height: 52px;
		margin-top: -26px;
		background: #fff;
		border: 2px solid #fff;
		box-shadow: 0 0 0 1px var(--line);
		font-size: 16px;
		overflow: hidden;
	}
	.badge img {
		width: 100%;
		height: 100%;
		object-fit: cover;
	}
	.clamp {
		display: -webkit-box;
		-webkit-line-clamp: 2;
		line-clamp: 2;
		-webkit-box-orient: vertical;
		overflow: hidden;
	}
</style>
