<script lang="ts">
	import Callout from './Callout.svelte';
	import Inlines from './Inlines.svelte';
	import type { Block, Inline } from '$lib/m6/types';

	let { blocks }: { blocks: Array<Block | { type: string }> } = $props();
	const KNOWN = new Set(['heading', 'paragraph', 'list', 'callout', 'table']);
	const known = $derived(blocks.filter((b): b is Block => KNOWN.has(b.type)));
	const plain = (parts: Inline[]) => parts.map((p) => p.text).join('');
	const anchor = (parts: Inline[], i: number) => `h-${i}-${plain(parts).toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 40)}`;
	$effect(() => {
		// An unknown block type is skipped; this keeps a trace for the team without showing anything to the reader.
		for (const b of blocks) if (!KNOWN.has(b.type)) console.warn('help article: unknown block type skipped', b.type);
	});
</script>

<div class="m6-art">
	{#each known as b, i (i)}
		{#if b.type === 'heading'}
			{#if b.level === 2}<h2 id={anchor(b.inlines, i)} tabindex="-1"><Inlines parts={b.inlines} /></h2>
			{:else}<h3 id={anchor(b.inlines, i)} tabindex="-1"><Inlines parts={b.inlines} /></h3>{/if}
		{:else if b.type === 'paragraph'}
			<p><Inlines parts={b.inlines} /></p>
		{:else if b.type === 'list'}
			{#if b.ordered}<ol>{#each b.items as it, j (j)}<li><Inlines parts={it} /></li>{/each}</ol>
			{:else}<ul>{#each b.items as it, j (j)}<li><Inlines parts={it} /></li>{/each}</ul>{/if}
		{:else if b.type === 'callout'}
			<Callout tone={b.tone}><Inlines parts={b.inlines} /></Callout>
		{:else if b.type === 'table'}
			<div class="m6-tw" role="region" aria-label="Table" tabindex="0">
				<table>
					<thead><tr>{#each b.header as h, j (j)}<th scope="col"><Inlines parts={h} /></th>{/each}</tr></thead>
					<tbody>{#each b.rows as row, r (r)}<tr>{#each row as cell, c (c)}{#if c === 0}<th scope="row"><Inlines parts={cell} /></th>{:else}<td><Inlines parts={cell} /></td>{/if}{/each}</tr>{/each}</tbody>
				</table>
			</div>
		{/if}
	{/each}
</div>
