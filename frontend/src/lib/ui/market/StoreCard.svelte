<script lang="ts">
	import VerifiedBadge from './VerifiedBadge.svelte';
	import Heart from './Heart.svelte';
	import Arrow from '$lib/ui/Arrow.svelte';
	import { categoryIcon } from '$lib/market/category-icon';
	import { countryName, initials, percent } from '$lib/market/format';
	import type { StoreCardData } from '$lib/market/types';
	let { s }: { s: StoreCardData } = $props();
	const TONES = ['t-b', 't-v', 't-g', 't-a', 't-c', 't-r'];
	const tone = $derived(TONES[[...s.slug].reduce((n, c) => n + c.charCodeAt(0), 0) % TONES.length]);
	const Icon = $derived(categoryIcon(s.main_products ?? s.name));
	const resp = $derived(percent(s.response_rate));
	const ontime = $derived(percent(s.on_time_rate));
	const stats = $derived(
		[
			s.years_on_saudaro > 0 ? [`${s.years_on_saudaro} yr${s.years_on_saudaro === 1 ? '' : 's'}`, 'On Saudaro'] : null,
			resp ? [resp, 'Response'] : null,
			ontime ? [ontime, 'On time'] : null
		].filter((x): x is string[] => x !== null)
	);
</script>

<a class="card stc-sc lift col" href="/s/{s.slug}" data-sveltekit-preload-data="hover">
	<div class="stc-cover {tone}">
		<span class="stc-ci"><Icon size={26} weight="duotone" aria-hidden="true" /></span>
		<span class="stc-big" aria-hidden="true">{initials(s.name)}</span>
		<span class="stc-heart"><Heart kind="stores" id={s.slug} label={s.name} /></span>
	</div>
	<div class="col g16 stc-body">
		<div class="row g12">
			<span class="avatar stc-badge">{#if s.logo}<img src={s.logo} alt="" />{:else}{initials(s.name)}{/if}</span>
			<span class="grow">
				<h3>{s.name}</h3>
				<div class="muted sm stc-clamp1">{s.city ? `${s.city}, ` : ''}{countryName(s.country)}</div>
			</span>
		</div>
		<div class="row g8 wrapf"><VerifiedBadge level={s.level} /></div>
		{#if s.main_products}<p class="sm muted stc-clamp">{s.main_products}</p>{/if}
		{#if stats.length}
			<div class="stc-stats" style="--n:{stats.length}">
				{#each stats as [v, l] (l)}<div class="stat"><b>{v}</b><span>{l}</span></div>{/each}
			</div>
		{/if}
		<span class="btn btn-o w100 stc-vs">View store<Arrow /></span>
	</div>
</a>

<style>
	.stc-sc {
		overflow: hidden;
		color: var(--ink);
		height: 100%;
	}
	.stc-sc:hover {
		text-decoration: none;
		color: var(--ink);
	}
	.stc-cover {
		position: relative;
		height: 88px;
		display: flex;
		align-items: center;
		justify-content: space-between;
		padding: 0 24px;
		overflow: hidden;
	}
	.stc-ci {
		opacity: 0.9;
		display: flex;
	}
	.stc-big {
		font: 700 54px var(--f);
		opacity: 0.12;
		letter-spacing: -0.04em;
	}
	.stc-heart {
		position: absolute;
		top: 8px;
		right: 8px;
		display: flex;
	}
	.stc-cover:has(.stc-heart) .stc-big {
		margin-right: 36px;
	}
	.stc-body {
		padding: 20px;
		flex: 1;
	}
	.stc-body h3 {
		font-size: 17px;
	}
	.stc-badge {
		width: 48px;
		height: 48px;
		border-radius: 12px;
		background: #fff;
		font-size: 15px;
		color: var(--brand);
		overflow: hidden;
	}
	.stc-badge img {
		width: 100%;
		height: 100%;
		object-fit: cover;
	}
	.stc-stats {
		display: grid;
		grid-template-columns: repeat(var(--n), minmax(0, 1fr));
		gap: 8px;
		margin-top: auto;
	}
	.stat b {
		font-size: 18px;
	}
	.stc-vs {
		margin-top: 4px;
	}
	.stc-clamp1 {
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	.stc-clamp {
		display: -webkit-box;
		-webkit-line-clamp: 2;
		line-clamp: 2;
		-webkit-box-orient: vertical;
		overflow: hidden;
	}
</style>
