<script lang="ts">
	import Dialog from '$lib/ui/rfq/Dialog.svelte';
	import { showHs } from '$lib/m6/text';
	import MagnifyingGlass from 'phosphor-svelte/lib/MagnifyingGlass';

	let { open = $bindable(), onpick }: { open: boolean; onpick: (code: string) => void } = $props();
	let q = $state('');
	let hits = $state<Array<{ code: string; description: string }> | null>(null);
	let hint = $state(false);
	let hi = $state(0);
	let seq = 0;
	let timer: ReturnType<typeof setTimeout> | undefined;
	let box: HTMLInputElement | undefined = $state();
	$effect(() => { if (open) queueMicrotask(() => box?.focus()); });

	async function run() {
		const t = q.trim();
		hint = t.length > 0 && t.length < 2;
		if (t.length < 2) { hits = null; return; }
		const mine = ++seq;
		try {
			const res = await fetch(`/api/v1/public/hs/suggest?q=${encodeURIComponent(t.slice(0, 80))}`);
			if (!res.ok) throw new Error();
			const body = (await res.json()) as { items: Array<{ code: string; description: string }> };
			if (mine === seq) { hits = body.items; hi = 0; }
		} catch { if (mine === seq) hits = []; }
	}
	function type() { clearTimeout(timer); timer = setTimeout(run, 250); }
	function use(code: string) { onpick(code); open = false; q = ''; hits = null; }
	function key(e: KeyboardEvent) {
		if (!hits?.length) return;
		if (e.key === 'ArrowDown') { e.preventDefault(); hi = Math.min(hi + 1, hits.length - 1); }
		else if (e.key === 'ArrowUp') { e.preventDefault(); hi = Math.max(hi - 1, 0); }
		else if (e.key === 'Enter') { e.preventDefault(); use(hits[hi].code); }
	}
</script>

<Dialog bind:open title="Find an HS code">
	<div class="body">
		<label class="fld" for="hsp-q"><span class="lbl">Describe the product</span>
			<span class="inp"><MagnifyingGlass size={18} aria-hidden="true" /><input id="hsp-q" bind:this={box} type="search" inputmode="search" enterkeyhint="search" maxlength="80" placeholder="For example basmati rice" bind:value={q} oninput={type} onkeydown={key} autocomplete="off" /></span>
			{#if hint}<span class="hint" role="status">Type at least 2 letters</span>{/if}
		</label>
		{#if hits}
			<ul class="hs-list" role="listbox" aria-label="Suggested codes">
				{#each hits as h, i (h.code)}
					<li role="option" aria-selected={i === hi}>
						<button type="button" class="hs-row" class:on={i === hi} onclick={() => use(h.code)} onmouseenter={() => (hi = i)}>
							<b class="hs-code">{showHs(h.code)}</b>
							<span class="hs-d">{h.description}</span>
							<span class="hs-use">Use</span>
						</button>
					</li>
				{/each}
				{#if !hits.length}<li class="hs-none">No codes found. Try a simpler word like rice or cotton.</li>{/if}
			</ul>
		{/if}
	</div>
	<footer style="justify-content:space-between;align-items:center">
		<span class="note" style="margin:0">Want more detail? Open the <a href="/tools/hs-code-finder">HS code finder</a>.</span>
		<button type="button" class="btn btn-t" onclick={() => (open = false)}>Close</button>
	</footer>
</Dialog>

<style>
	.hs-list {
		list-style: none;
		margin: 4px 0 0;
		padding: 4px;
		border: 1px solid var(--line);
		border-radius: 12px;
		max-height: 280px;
		overflow: auto;
		display: flex;
		flex-direction: column;
		gap: 2px;
	}
	.hs-row {
		display: grid;
		grid-template-columns: auto 1fr auto;
		align-items: center;
		gap: 12px;
		width: 100%;
		padding: 10px 12px;
		border: 0;
		border-radius: 8px;
		background: transparent;
		text-align: left;
		cursor: pointer;
		font: inherit;
		color: var(--ink);
	}
	.hs-row.on,
	.hs-row:hover {
		background: #f3f5f9;
	}
	.hs-code {
		font-variant-numeric: tabular-nums;
		font-weight: 600;
		color: var(--brand);
		background: #e9f0fc;
		padding: 2px 8px;
		border-radius: 6px;
		font-size: 13px;
	}
	.hs-d {
		font-size: 14px;
		color: var(--ink2);
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.hs-use {
		font-size: 12.5px;
		font-weight: 600;
		color: var(--brand);
		opacity: 0;
		transition: opacity 0.15s;
	}
	.hs-row.on .hs-use,
	.hs-row:hover .hs-use {
		opacity: 1;
	}
	.hs-none {
		padding: 14px;
		color: var(--muted);
		font-size: 14px;
	}
</style>
