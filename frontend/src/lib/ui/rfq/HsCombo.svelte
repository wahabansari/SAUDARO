<script lang="ts">
	import { showHs } from '$lib/m6/text';

	interface Hit { code: string; description: string }
	let { id, value = $bindable(), seed = '', disabled = false, invalid = false, describedby }: { id: string; value: string; seed?: string; disabled?: boolean; invalid?: boolean; describedby?: string } = $props();

	let open = $state(false);
	let hits = $state<Hit[] | null>(null);
	let loading = $state(false);
	let hi = $state(0);
	let timer: ReturnType<typeof setTimeout> | undefined;
	let ticket = 0;

	// What to search for: the digits typed so far, otherwise the product title as a starting point.
	const term = $derived(value.trim().length >= 2 ? value.trim() : seed.trim());

	async function run() {
		const q = term;
		if (q.length < 2) { hits = null; return; }
		const mine = ++ticket;
		loading = true;
		try {
			const res = await fetch(`/api/v1/public/hs/suggest?q=${encodeURIComponent(q.slice(0, 80))}`);
			if (!res.ok) throw new Error();
			const body = (await res.json()) as { items: Hit[] };
			if (mine === ticket) { hits = body.items.slice(0, 8); hi = 0; }
		} catch {
			if (mine === ticket) hits = [];
		} finally {
			if (mine === ticket) loading = false;
		}
	}
	function schedule() {
		clearTimeout(timer);
		timer = setTimeout(run, 220);
	}
	function pick(h: Hit) {
		value = h.code.replace(/\D/g, '');
		open = false;
	}
	function key(e: KeyboardEvent) {
		if (e.key === 'Escape') return void (open = false);
		if (!open || !hits?.length) return;
		if (e.key === 'ArrowDown') { e.preventDefault(); hi = Math.min(hi + 1, hits.length - 1); }
		else if (e.key === 'ArrowUp') { e.preventDefault(); hi = Math.max(hi - 1, 0); }
		else if (e.key === 'Enter') { e.preventDefault(); pick(hits[hi]); }
	}
</script>

<div class="hs-wrap">
	<div class="inp" class:bad={invalid}>
		<input {id} inputmode="numeric" role="combobox" aria-expanded={open} aria-controls="{id}-list" aria-autocomplete="list" autocomplete="off" maxlength="12" placeholder="Search by product or type the code" {disabled} aria-describedby={describedby} aria-invalid={invalid}
			bind:value
			oninput={() => { value = value.replace(/[^\d.]/g, '').replace(/\./g, ''); open = true; schedule(); }}
			onfocus={() => { open = true; void run(); }}
			onblur={() => setTimeout(() => (open = false), 120)}
			onkeydown={key} />
	</div>
	{#if open && !disabled && (loading || hits !== null)}
		<div class="hs-pop" id="{id}-list" role="listbox">
			{#if hits?.length}
				<div class="hs-hd">{value.trim().length >= 2 ? 'Matching codes' : 'Suggested for your product'}</div>
				{#each hits as h, i (h.code)}
					<button type="button" role="option" aria-selected={i === hi} class="hs-opt" class:on={i === hi} onmousedown={(e) => e.preventDefault()} onclick={() => pick(h)} onmouseenter={() => (hi = i)}>
						<b>{showHs(h.code)}</b><span>{h.description}</span>
					</button>
				{/each}
			{:else if loading}
				<div class="hs-empty">Searching…</div>
			{:else}
				<div class="hs-empty">No codes found. Try a simpler word like rice or cotton. You can leave this empty.</div>
			{/if}
		</div>
	{/if}
</div>
