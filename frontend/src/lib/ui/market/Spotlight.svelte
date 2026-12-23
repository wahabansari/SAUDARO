<script lang="ts">
	import { goto } from '$app/navigation';
	import MagnifyingGlass from 'phosphor-svelte/lib/MagnifyingGlass';
	import Storefront from 'phosphor-svelte/lib/Storefront';
	import Package from 'phosphor-svelte/lib/Package';
	import SquaresFour from 'phosphor-svelte/lib/SquaresFour';
	import Question from 'phosphor-svelte/lib/Question';
	import ArrowRight from 'phosphor-svelte/lib/ArrowRight';
	import ClockCounterClockwise from 'phosphor-svelte/lib/ClockCounterClockwise';
	import FileText from 'phosphor-svelte/lib/FileText';
	import Calculator from 'phosphor-svelte/lib/Calculator';
	import SealCheck from 'phosphor-svelte/lib/SealCheck';
	import { call } from '$lib/rfq/client';
	import type { CategoryNode } from '$lib/market/types';
	import type { Component } from 'svelte';

	interface Row { href: string; icon: Component<{ size?: number; weight?: 'duotone' | 'regular'; 'aria-hidden'?: 'true' }>; title: string; text: string; group: string }
	let { open = $bindable(), categories }: { open: boolean; categories: CategoryNode[] } = $props();

	const RECENT_KEY = 'sd-recent-searches';
	const QUICK: Row[] = [
		{ href: '/rfqs/new', icon: FileText, title: 'Post an RFQ', text: 'Ask stores for quotations', group: 'Quick actions' },
		{ href: '/stores', icon: Storefront, title: 'Browse verified stores', text: 'Sorted by trust level', group: 'Quick actions' },
		{ href: '/tools/landed-cost', icon: Calculator, title: 'Landed cost calculator', text: 'Real price, delivered', group: 'Quick actions' },
		{ href: '/trust/verification', icon: SealCheck, title: 'Verification levels', text: 'What Saudaro checks', group: 'Quick actions' }
	];

	let q = $state('');
	let rows = $state<Row[]>([]);
	let active = $state(0);
	let busy = $state(false);
	let failed = $state(false);
	let recent = $state<string[]>([]);
	let input = $state<HTMLInputElement>();
	let dlg = $state<HTMLDialogElement>();
	let timer: ReturnType<typeof setTimeout> | undefined;
	let seq = 0;
	const id = $props.id();

	const term = $derived(q.trim());
	const catRows = $derived(
		term.length < 2
			? []
			: categories
					.filter((c) => c.name.toLowerCase().includes(term.toLowerCase()))
					.slice(0, 3)
					.map((c): Row => ({ href: `/catalog/${c.slug}`, icon: SquaresFour, title: c.name, text: 'Category', group: 'Categories' }))
	);
	const idle = $derived(term.length < 2);
	const list = $derived<Row[]>(
		idle
			? [...recent.map((r): Row => ({ href: `/catalog?q=${encodeURIComponent(r)}`, icon: ClockCounterClockwise, title: r, text: 'Recent search', group: 'Recent' })), ...QUICK]
			: [...catRows, ...rows, { href: `/catalog?q=${encodeURIComponent(term)}`, icon: MagnifyingGlass, title: `Search all for “${term}”`, text: 'Products and stores', group: 'Search' }]
	);
	const groups = $derived([...new Set(list.map((r) => r.group))]);

	$effect(() => {
		if (!dlg) return;
		if (open && !dlg.open) {
			dlg.showModal();
			q = '';
			rows = [];
			active = 0;
			failed = false;
			try {
				recent = (JSON.parse(localStorage.getItem(RECENT_KEY) ?? '[]') as string[]).slice(0, 4);
			} catch {
				recent = [];
			}
			queueMicrotask(() => input?.focus());
		}
		if (!open && dlg.open) dlg.close();
	});

	// Results arrive a moment after typing stops; only the newest request may fill the list.
	$effect(() => {
		const t = term;
		clearTimeout(timer);
		if (t.length < 2) {
			rows = [];
			busy = false;
			return;
		}
		busy = true;
		timer = setTimeout(async () => {
			const mine = ++seq;
			try {
				const [p, s] = await Promise.all([
					call<{ items: Array<{ slug: string; title: string; store: { slug: string; name: string } }> }>('GET', `products?q=${encodeURIComponent(t)}&limit=4`),
					call<{ items: Array<{ slug: string; name: string; city: string | null; country: string }> }>('GET', `stores?q=${encodeURIComponent(t)}&limit=3`)
				]);
				if (mine !== seq) return;
				rows = [
					...p.items.slice(0, 4).map((i): Row => ({ href: `/p/${i.store.slug}/${i.slug}`, icon: Package, title: i.title, text: i.store.name, group: 'Products' })),
					...s.items.slice(0, 3).map((i): Row => ({ href: `/s/${i.slug}`, icon: Storefront, title: i.name, text: [i.city, i.country].filter(Boolean).join(', '), group: 'Stores' }))
				];
				failed = false;
			} catch {
				if (mine === seq) {
					rows = [];
					failed = true;
				}
			} finally {
				if (mine === seq) busy = false;
			}
			active = 0;
		}, 180);
		return () => clearTimeout(timer);
	});

	function remember(t: string) {
		if (t.length < 2) return;
		const next = [t, ...recent.filter((r) => r.toLowerCase() !== t.toLowerCase())].slice(0, 4);
		try {
			localStorage.setItem(RECENT_KEY, JSON.stringify(next));
		} catch {
			// Private mode: recent searches are just not saved.
		}
	}
	function go(row: Row | undefined) {
		if (!row) return;
		if (!idle) remember(term);
		open = false;
		void goto(row.href);
	}
	function key(e: KeyboardEvent) {
		if (e.key === 'ArrowDown') {
			e.preventDefault();
			active = (active + 1) % list.length;
		} else if (e.key === 'ArrowUp') {
			e.preventDefault();
			active = (active - 1 + list.length) % list.length;
		} else if (e.key === 'Enter') {
			e.preventDefault();
			go(list[active]);
		}
		queueMicrotask(() => document.getElementById(`${id}-o${active}`)?.scrollIntoView({ block: 'nearest' }));
	}
</script>

<dialog bind:this={dlg} class="sp" aria-label="Search" oncancel={(e) => { e.preventDefault(); open = false; }} onclick={(e) => { if (e.target === dlg) open = false; }}>
	{#if open}
		<div class="sp-in" role="combobox" aria-expanded="true" aria-haspopup="listbox" aria-controls="{id}-l">
			<div class="sp-bar">
				<MagnifyingGlass size={20} aria-hidden="true" />
				<input bind:this={input} bind:value={q} onkeydown={key} type="text" placeholder="Search products, stores, categories" aria-label="Search" aria-autocomplete="list" aria-activedescendant="{id}-o{active}" maxlength="80" autocomplete="off" spellcheck="false" />
				{#if busy}<span class="sp-spin" aria-label="Searching"></span>{/if}
				<kbd>esc</kbd>
			</div>
			<div class="sp-list" id="{id}-l" role="listbox">
				{#each groups as g (g)}
					<div class="sp-h">{g}</div>
					{#each list as r, i (r.group + r.href + i)}
						{#if r.group === g}
							<a id="{id}-o{i}" role="option" aria-selected={i === active} class="sp-r" class:on={i === active} href={r.href} onmousemove={() => (active = i)} onclick={(e) => { e.preventDefault(); go(r); }}>
								<span class="sp-ic"><r.icon size={18} weight="duotone" aria-hidden="true" /></span>
								<span class="sp-t"><b>{r.title}</b><small>{r.text}</small></span>
								<ArrowRight size={14} class="sp-go" aria-hidden="true" />
							</a>
						{/if}
					{/each}
				{/each}
				{#if failed}<p class="sp-note"><Question size={16} aria-hidden="true" /> We could not load suggestions. Press Enter to search anyway.</p>{/if}
				{#if !idle && !busy && !failed && !rows.length && !catRows.length}<p class="sp-note">No suggestions for “{term}”. Press Enter to search everything.</p>{/if}
			</div>
			<footer class="sp-f"><span><kbd>↑</kbd><kbd>↓</kbd> move</span><span><kbd>↵</kbd> open</span><span class="sp-hint">Tip: press <kbd>/</kbd> or <kbd>Ctrl</kbd> <kbd>K</kbd> anywhere</span></footer>
		</div>
	{/if}
</dialog>

<style>
	.sp { border: 0; padding: 0; background: transparent; width: min(640px, calc(100vw - 24px)); margin: 12vh auto auto; max-height: 76vh; overflow: visible; color: var(--ink); }
	.sp::backdrop { background: rgba(11, 27, 58, 0.45); backdrop-filter: blur(3px); animation: spf 0.16s ease; }
	.sp[open] .sp-in { animation: spi 0.2s cubic-bezier(0.2, 0.8, 0.2, 1); }
	@keyframes spf { from { opacity: 0; } }
	@keyframes spi { from { opacity: 0; transform: translateY(-8px) scale(0.985); } }
	.sp-in { background: #fff; border-radius: 12px; box-shadow: 0 0 0 1px rgba(11, 27, 58, 0.08), 0 30px 80px -20px rgba(11, 27, 58, 0.45); overflow: hidden; display: flex; flex-direction: column; max-height: 76vh; }
	.sp-bar { display: flex; align-items: center; gap: 10px; padding: 0 14px; height: 52px; border-bottom: 1px solid var(--line, #e3e7f0); color: var(--muted); }
	.sp-bar input { flex: 1; border: 0; outline: 0; box-shadow: none; font: 400 15px var(--f, inherit); color: var(--ink); background: transparent; min-width: 0; }
	.sp-bar input::placeholder { color: #9aa6bd; }
	kbd { font: 600 11px var(--f, inherit); background: #f1f4f9; border: 1px solid #e3e7f0; border-bottom-width: 2px; border-radius: 6px; padding: 1px 6px; color: var(--ink2, #44516b); }
	.sp-spin { width: 16px; height: 16px; border-radius: 50%; border: 2px solid #d6def0; border-top-color: var(--brand); animation: sps 0.7s linear infinite; }
	@keyframes sps { to { transform: rotate(360deg); } }
	.sp-list { overflow-y: auto; padding: 0; max-height: 320px; }
	.sp-list::-webkit-scrollbar { width: 6px; background: transparent; }
	.sp-list::-webkit-scrollbar-button, .sp-list::-webkit-scrollbar-track { display: none; }
	.sp-list::-webkit-scrollbar-thumb { background: transparent; border-radius: 6px; }
	.sp-list:hover::-webkit-scrollbar-thumb { background: #d5dbe6; }
	.sp-h { font-size: 11px; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase; color: var(--muted); padding: 7px 14px; background: #f6f8fb; border-bottom: 1px solid #f1f3f7; }
	.sp-r { display: flex; align-items: center; gap: 10px; padding: 6px 14px; min-height: 36px; border-bottom: 1px solid #f1f3f7; border-radius: 0; color: var(--ink); text-decoration: none; }
	.sp-r.on { background: #f2f5fa; }
	.sp-ic { width: 26px; height: 26px; border-radius: 6px; background: var(--tint, #eef3ff); color: var(--brand); display: grid; place-items: center; flex: none; }
	.sp-r.on .sp-ic { background: #fff; }
	.sp-t { min-width: 0; flex: 1; }
	.sp-t b { display: block; font-weight: 500; font-size: 14px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
	.sp-t small { display: block; font-size: 12px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
	.sp-r :global(.sp-go) { opacity: 0; transform: translateX(-4px); transition: opacity 0.15s, transform 0.2s; color: var(--brand); }
	.sp-r.on :global(.sp-go) { opacity: 1; transform: none; }
	.sp-note { display: flex; gap: 8px; align-items: center; margin: 0; padding: 10px 14px; font-size: 13px; color: var(--muted); }
	.sp-f { display: flex; gap: 14px; align-items: center; padding: 7px 14px; border-top: 1px solid var(--line, #e3e7f0); font-size: 12px; color: var(--muted); background: #fafbfe; }
	.sp-f kbd { margin-right: 4px; }
	.sp-hint { margin-left: auto; }
	@media (max-width: 640px) { .sp { margin-top: 8vh; } .sp-hint, .sp-bar kbd { display: none; } }
	@media (prefers-reduced-motion: reduce) { .sp[open] .sp-in, .sp::backdrop, .sp-spin { animation: none; } }
</style>
