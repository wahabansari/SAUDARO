<script lang="ts">
	import StateMessage from '$lib/ui/StateMessage.svelte';
	import Arrow from '$lib/ui/Arrow.svelte';
	import BookOpen from 'phosphor-svelte/lib/BookOpen';
	import { onMount } from 'svelte';
	import { page } from '$app/state';
	import Crumbs from '$lib/ui/m6/Crumbs.svelte';
	import FeedbackBar from '$lib/ui/m6/FeedbackBar.svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	import { matchesTerm } from '$lib/m6/text';
	import type { GlossaryTerm } from '$lib/m6/types';

	let { data } = $props();
	let q = $state('');
	let applied = $state('');
	let timer: ReturnType<typeof setTimeout> | undefined;
	let focused = $state('');
	const all = $derived((data.letters ?? []).flatMap((l) => l.terms));
	const groups = $derived(
		(data.letters ?? []).map((l) => ({ letter: l.letter, terms: l.terms.filter((t) => matchesTerm(t, applied)) })).filter((g) => g.terms.length)
	);
	const present = $derived(new Set((data.letters ?? []).map((l) => l.letter)));
	const total = $derived(groups.reduce((n, g) => n + g.terms.length, 0));
	const LETTERS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'.split('');
	const bySlug = $derived(new Map(all.map((t) => [t.slug, t] as const)));

	function onInput() {
		clearTimeout(timer);
		timer = setTimeout(() => (applied = q), 150);
	}
	/** A slug or an alias opens its main entry. */
	function resolve(key: string): GlossaryTerm | undefined {
		const k = key.toLowerCase();
		return bySlug.get(k) ?? all.find((t) => t.aliases.some((a) => a.toLowerCase() === k));
	}
	function open(key: string) {
		const t = resolve(key);
		if (!t) return; // a link that does not exist opens the page at the top, no error
		focused = t.slug;
		queueMicrotask(() => {
			const el = document.getElementById(`term-${t.slug}`);
			el?.scrollIntoView({ block: 'start' });
			el?.querySelector<HTMLElement>('h3')?.focus({ preventScroll: true });
		});
	}
	onMount(() => {
		const key = page.url.searchParams.get('term') ?? location.hash.replace(/^#term-/, '');
		if (key) open(key);
	});
	/** Highlights matches as text and mark parts, never as HTML. */
	function pieces(text: string): Array<{ t: string; hit: boolean }> {
		const n = applied.trim();
		if (!n) return [{ t: text, hit: false }];
		const out: Array<{ t: string; hit: boolean }> = [];
		const low = text.toLowerCase();
		const needle = n.toLowerCase();
		let i = 0;
		for (;;) {
			const j = low.indexOf(needle, i);
			if (j < 0) break;
			if (j > i) out.push({ t: text.slice(i, j), hit: false });
			out.push({ t: text.slice(j, j + needle.length), hit: true });
			i = j + needle.length;
		}
		if (i < text.length) out.push({ t: text.slice(i), hit: false });
		return out;
	}
</script>

<Meta title="Trade glossary" description="Plain definitions of import and export words: Incoterms, HS code, letter of credit, bill of lading, proforma invoice and more." />
<div class="wrap m6">
	<div class="ph">
	<Crumbs trail={[['Guides', '/help#guides']]} current="Trade glossary" />
	<h1>Trade glossary</h1>
	<p class="lead">Short, plain definitions of the words you will meet in import and export.</p>
	</div>
	<form class="m6-search" role="search" style="margin-top:16px" onsubmit={(e) => { e.preventDefault(); clearTimeout(timer); applied = q; }}>
		<div class="box">
			<label class="vh" for="gl-q">Search the glossary</label>
			<input id="gl-q" type="search" inputmode="search" enterkeyhint="search" maxlength="80" placeholder="Search a word, for example letter of credit" bind:value={q} oninput={onInput} />
		</div>
	</form>
	<p class="note" aria-live="polite" style="margin-top:8px">{#if applied}{total} {total === 1 ? 'term matches' : 'terms match'}{/if}</p>

	{#if data.letters === null}
		<p class="card" style="padding:20px;margin-top:20px">The glossary is not available now. Please <a href="/guides/glossary">try again</a> in a minute.</p>
	{:else}
		<div class="m6-gl">
			<nav class="m6-letters" aria-label="Letters">
				{#each LETTERS as l (l)}{#if present.has(l)}<a href="#letter-{l}">{l}</a>{:else}<span aria-hidden="true">{l}</span>{/if}{/each}
			</nav>
			<div>
				{#each groups as g (g.letter)}
					<h2 class="m6-ltr" id="letter-{g.letter}">{g.letter}</h2>
					{#each g.terms as t (t.slug)}
						<div class="m6-term" class:focus={focused === t.slug} id="term-{t.slug}">
							<h3 tabindex="-1">{#each pieces(t.term) as p, i (i)}{#if p.hit}<mark>{p.t}</mark>{:else}{p.t}{/if}{/each}</h3>
							{#if t.aliases.length}<div class="also">Also called {t.aliases.join(', ')}</div>{/if}
							<p>{#each pieces(t.definition) as p, i (i)}{#if p.hit}<mark>{p.t}</mark>{:else}{p.t}{/if}{/each}</p>
							{#if t.related.length}
								<div class="rel">Related: {#each t.related.filter((r) => bySlug.has(r)) as r (r)}<a href="#term-{r}" onclick={() => open(r)}>{bySlug.get(r)?.term}</a>{/each}</div>
							{/if}
						</div>
					{/each}
				{:else}
					<StateMessage icon={BookOpen} title="No terms match" text="Try a shorter word, or look in the help centre."><a class="btn btn-o" href="/help">Open help centre<Arrow /></a></StateMessage>
				{/each}
			</div>
		</div>
	{/if}
	<FeedbackBar pageKey="guide:glossary" />
</div>
