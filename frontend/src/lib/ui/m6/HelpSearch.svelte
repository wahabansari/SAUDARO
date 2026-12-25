<script lang="ts">
	import { goto } from '$app/navigation';
	import MagnifyingGlass from 'phosphor-svelte/lib/MagnifyingGlass';
	import X from 'phosphor-svelte/lib/X';
	import Button from '$lib/ui/Button.svelte';
	import { hitHref, splitSnippet } from '$lib/m6/text';
	import type { HelpHit } from '$lib/m6/types';

	let { initial = '' }: { initial?: string } = $props();
	let q = $state('');
	$effect.pre(() => { q = initial; });
	let hits = $state<HelpHit[] | null>(null);
	let open = $state(false);
	let hint = $state(false);
	let seq = 0;
	let timer: ReturnType<typeof setTimeout> | undefined;
	const KIND: Record<string, string> = { article: 'Article', faq: 'FAQ', term: 'Term' };

	async function run() {
		const t = q.trim();
		hint = t.length > 0 && t.length < 2;
		if (t.length < 2) { hits = null; open = false; return; }
		const mine = ++seq;
		try {
			const res = await fetch(`/api/v1/public/help/search?q=${encodeURIComponent(t.slice(0, 80))}`);
			if (!res.ok) throw new Error();
			const body = (await res.json()) as { items: HelpHit[] };
			if (mine === seq) { hits = body.items.slice(0, 6); open = true; }
		} catch {
			if (mine === seq) { hits = []; open = true; }
		}
	}
	function onInput() { clearTimeout(timer); timer = setTimeout(run, 250); }
	function submit(e: SubmitEvent) {
		e.preventDefault();
		clearTimeout(timer);
		const t = q.trim();
		if (t.length < 2) { hint = true; return; }
		void goto(`/help?q=${encodeURIComponent(t.slice(0, 80))}`);
		open = false;
	}
	function clear() { q = ''; hits = null; open = false; hint = false; }
</script>

<form class="m6-search" role="search" onsubmit={submit} onkeydown={(e) => e.key === 'Escape' && (open = false)}>
	<div class="box">
		<label class="vh" for="help-q">Search the help centre</label>
		<input id="help-q" type="search" inputmode="search" enterkeyhint="search" maxlength="80" autocomplete="off" placeholder="Search for help, for example proforma" bind:value={q} oninput={onInput} aria-expanded={open} aria-controls="help-hits" />
		{#if q}<button type="button" class="ibtn" style="position:absolute;right:8px;top:8px" aria-label="Clear search" onclick={clear}><X size={16} aria-hidden="true" weight="duotone" /></button>{/if}
		{#if open && hits}
			<div class="m6-results" id="help-hits">
				{#each hits as h (h.path + h.title)}
					<a href={hitHref(h.path)} onclick={() => (open = false)}>
						<span class="k">{KIND[h.kind] ?? h.kind}</span> <b>{h.title}</b>
						<small>{#each splitSnippet(h.snippet) as p, i (i)}{#if p.hit}<mark>{p.text}</mark>{:else}{p.text}{/if}{/each}</small>
					</a>
				{:else}
					<div style="padding:14px">No results. Try fewer words or <a href="/contact">contact support</a>.</div>
				{/each}
			</div>
		{/if}
	</div>
	<Button type="submit" size="lg"><MagnifyingGlass size={18} aria-hidden="true" weight="duotone" /> Search</Button>
</form>
{#if hint}<p class="note" role="status">Type at least 2 letters</p>{/if}
<p class="vh" aria-live="polite">{hits ? `${hits.length} results` : ''}</p>
