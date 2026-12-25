<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import CaretRight from 'phosphor-svelte/lib/CaretRight';
	import MagnifyingGlass from 'phosphor-svelte/lib/MagnifyingGlass';
	import Storefront from 'phosphor-svelte/lib/Storefront';
	import StoreCard from '$lib/ui/market/StoreCard.svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	import { gate, toasts } from '$lib/market/state.svelte';
	import type { StoreCardData } from '$lib/market/types';

	let { data } = $props();
	const f = $derived(data.filters);
	const categories = $derived(page.data.categories as Array<{ slug: string; name: string }>);
	let more = $state<StoreCardData[]>([]);
	let cursor = $state<string | null>(null);
	let loading = $state(false);
	let text = $state('');
	$effect(() => {
		more = [];
		cursor = data.list.next_cursor;
		text = f.q;
	});
	const items = $derived([...data.list.items, ...more]);
	const verifiedOnly = $derived(f.level === '2' || f.level === '3');

	function go(patch: Record<string, string>) {
		const p = new URLSearchParams();
		for (const [k, v] of Object.entries({ ...f, ...patch })) if (v) p.set(k, v);
		void goto(`/stores${p.size ? `?${p}` : ''}`, { replaceState: true, keepFocus: true, noScroll: true });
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
			const q = new URLSearchParams(data.apiQuery);
			q.set('cursor', cursor);
			const res = await fetch(`/api/v1/stores?${q}`);
			if (res.status === 429) return gate.show('to see more stores');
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
</script>

<Meta title="Stores and exporters" description="Browse exporters and manufacturers with their verification level, certificates and shipping record on Saudaro." noindex={Boolean(f.q || f.category || f.country || f.level)} />

<section class="band">
	<div class="mesh"><i></i><i></i><i></i></div>
	<div class="wrap">
		<nav class="crumb" aria-label="Breadcrumb"><a href="/">Home</a><CaretRight size={13} aria-hidden="true" /><b>Stores</b></nav>
		<div class="col g16">
						<h1>{verifiedOnly ? 'Verified exporters and manufacturers' : 'Exporters and manufacturers'}</h1>
			<p class="muted" style="font-size:17px;max-width:720px">Open a store to see its certificates, shipping record and live listings. Each badge shows how far the store has been checked.</p>
			<div class="row g12 wrapf" style="margin-top:4px">
				<div class="inp" style="max-width:420px;flex:1"><MagnifyingGlass size={18} aria-hidden="true" weight="duotone" /><input type="search" placeholder="Search stores or products" aria-label="Search stores" bind:value={text} oninput={typed} maxlength="80" /></div>
				<label class="row g8 sm"><input type="checkbox" checked={verifiedOnly} onchange={(e) => go({ level: e.currentTarget.checked ? '2' : '' })} />Verified (Level 2+) only</label>
			</div>
			<div class="chiprow" role="group" aria-label="Category">
				<button type="button" class="tag lg {f.category === '' ? 'd' : ''}" aria-pressed={f.category === ''} onclick={() => go({ category: '' })}>All stores</button>
				{#each categories as c (c.slug)}<button type="button" class="tag lg {f.category === c.slug ? 'd' : ''}" aria-pressed={f.category === c.slug} onclick={() => go({ category: c.slug })}>{c.name}</button>{/each}
			</div>
		</div>
	</div>
</section>

<section class="sec" style="padding-top:32px">
	<div class="wrap">
		{#if items.length}
			<div class="grid">{#each items as s (s.slug)}<StoreCard {s} />{/each}</div>
			{#if cursor}<div style="display:flex;justify-content:center;padding-top:28px"><button type="button" class="btn btn-o" disabled={loading} onclick={loadMore}>{loading ? 'Loading…' : 'Load more'}</button></div>{/if}
		{:else}
			<div class="card empty col g12"><Storefront size={32} weight="duotone" aria-hidden="true" /><h2 style="font-size:20px">No stores match</h2><p>Try another category or clear the search.</p><button class="btn btn-p" type="button" onclick={() => goto('/stores')}>Show all stores</button></div>
		{/if}
	</div>
</section>

<style>
	.chiprow {
		display: flex;
		gap: 8px;
		overflow-x: auto;
		padding-bottom: 4px;
		scrollbar-width: none;
	}
	.chiprow .tag {
		cursor: pointer;
		flex: none;
	}
	.grid {
		display: grid;
		grid-template-columns: repeat(3, minmax(0, 1fr));
		gap: 20px;
	}
	.empty {
		padding: 56px 24px;
		align-items: center;
		text-align: center;
		color: var(--muted);
	}
	.empty h2 {
		color: var(--ink);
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
