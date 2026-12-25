<script lang="ts">
	import InfoTip from '$lib/ui/InfoTip.svelte';
	import type { Port } from '$lib/m6/types';

	interface Props { label: string; value: Port | null; error?: string | null; optional?: boolean; tip?: string; onpick?: (p: Port | null) => void }
	let { label, value = $bindable(), error = null, optional = false, tip, onpick }: Props = $props();
	const id = $props.id();
	let text = $state('');
	let items = $state<Port[]>([]);
	let open = $state(false);
	let loading = $state(false);
	let hi = $state(0);
	let seq = 0;
	let timer: ReturnType<typeof setTimeout> | undefined;
	$effect.pre(() => { if (value) text = `${value.name} (${value.unlocode})`; });

	async function load(q: string) {
		const mine = ++seq;
		loading = true;
		try {
			const res = await fetch(`/api/v1/public/ports?limit=20${q ? `&q=${encodeURIComponent(q.slice(0, 80))}` : ''}`);
			if (!res.ok) throw new Error();
			const body = (await res.json()) as { items: Port[] };
			if (mine === seq) { items = body.items; hi = 0; }
		} catch {
			if (mine === seq) items = [];
		} finally {
			if (mine === seq) loading = false;
		}
	}
	function type(e: Event & { currentTarget: HTMLInputElement }) {
		text = e.currentTarget.value;
		open = true;
		if (value) { value = null; onpick?.(null); }
		clearTimeout(timer);
		timer = setTimeout(() => load(text.trim()), 200);
	}
	function pick(p: Port) { value = p; text = `${p.name} (${p.unlocode})`; open = false; onpick?.(p); }
	function key(e: KeyboardEvent) {
		if (e.key === 'ArrowDown') { e.preventDefault(); open = true; hi = Math.min(hi + 1, items.length - 1); }
		else if (e.key === 'ArrowUp') { e.preventDefault(); hi = Math.max(hi - 1, 0); }
		else if (e.key === 'Enter' && open && items[hi]) { e.preventDefault(); pick(items[hi]); }
		else if (e.key === 'Escape') open = false;
	}
</script>

<div class="m6-f m6-combo">
	<div class="m6-lr"><label for={id}>{label}{#if optional}&nbsp;<span class="note">(optional)</span>{/if}</label>{#if tip}<InfoTip text={tip} {label} />{/if}</div>
	<input {id} class="m6-in" class:bad={error} role="combobox" aria-expanded={open} aria-controls="{id}-l" aria-autocomplete="list" aria-activedescendant={open && items[hi] ? `${id}-o${hi}` : undefined} autocomplete="off" placeholder="Type a port or code" value={text}
		oninput={type} onfocus={() => { open = true; if (!items.length) void load(text.trim()); }} onblur={() => setTimeout(() => (open = false), 120)} onkeydown={key} aria-invalid={!!error} />
	{#if open}
		<ul id="{id}-l" role="listbox" aria-label={label}>
			{#if loading && !items.length}<li role="option" aria-selected="false" aria-disabled="true">Loading…</li>{/if}
			{#each items as p, i (p.unlocode)}<li id="{id}-o{i}" role="option" aria-selected={i === hi} onmousedown={(e) => { e.preventDefault(); pick(p); }}>{p.name} <span class="note">{p.unlocode} · {p.country}</span></li>{/each}
			{#if !loading && !items.length}<li role="option" aria-selected="false" aria-disabled="true">No matches</li>{/if}
		</ul>
	{/if}
	{#if error}<span class="err">{error}</span>{/if}
</div>
