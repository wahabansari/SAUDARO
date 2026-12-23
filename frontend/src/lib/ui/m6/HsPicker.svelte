<script lang="ts">
	import Dialog from '$lib/ui/rfq/Dialog.svelte';
	import { showHs } from '$lib/m6/text';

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
	<div class="m6-f" style="padding:0 4px">
		<label for="hsp-q">Describe the product</label>
		<input id="hsp-q" bind:this={box} class="m6-in" type="search" inputmode="search" enterkeyhint="search" maxlength="80" placeholder="For example basmati rice" bind:value={q} oninput={type} onkeydown={key} />
		{#if hint}<span class="hint" role="status">Type at least 2 letters</span>{/if}
	</div>
	<ul class="m6-files" role="listbox" aria-label="Suggested codes" style="padding:0 4px 8px">
		{#each hits ?? [] as h, i (h.code)}
			<li role="option" aria-selected={i === hi} style={i === hi ? 'border-color:var(--brand)' : ''}>
				<span><b class="m6-code">{showHs(h.code)}</b> {h.description}</span>
				<button type="button" class="btn btn-o btn-sm" onclick={() => use(h.code)}>Use {showHs(h.code)}</button>
			</li>
		{/each}
		{#if hits && !hits.length}<li>No codes found. Try a simpler word like rice or cotton.</li>{/if}
	</ul>
	<p class="note" style="padding:0 4px 8px">Want more detail? Open the <a href="/tools/hs-code-finder">HS code finder</a>.</p>
</Dialog>
