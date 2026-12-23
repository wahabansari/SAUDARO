<script lang="ts">
	import Dialog from './Dialog.svelte';
	import Button from '$lib/ui/Button.svelte';
	import { call, describe } from '$lib/rfq/client';
	import { countryOf } from '$lib/rfq/format';
	import type { StoreCardData } from '$lib/market/types';

	let { open = $bindable(), selected = $bindable() }: { open: boolean; selected: string[] } = $props();
	const MAX = 50;
	let q = $state('');
	let results = $state<StoreCardData[]>([]);
	let names = $state<Record<string, string>>({});
	let loading = $state(false);
	let error = $state<string | null>(null);
	let timer: ReturnType<typeof setTimeout>;

	async function search() {
		loading = true;
		error = null;
		try {
			const qs = new URLSearchParams();
			if (q.trim().length >= 2) qs.set('q', q.trim());
			const r = await call<{ items: StoreCardData[] }>('GET', `stores?${qs}`);
			results = r.items;
			for (const s of r.items) names[s.slug] = s.name;
		} catch (e) {
			error = describe(e);
		} finally {
			loading = false;
		}
	}
	$effect(() => {
		if (open && results.length === 0) void search();
	});
	const typed = () => {
		clearTimeout(timer);
		timer = setTimeout(search, 300);
	};
	function toggle(slug: string) {
		if (selected.includes(slug)) selected = selected.filter((s) => s !== slug);
		else if (selected.length < MAX) selected = [...selected, slug];
	}
</script>

<Dialog bind:open title="Invite stores" wide>
	<div class="body">
		<p class="muted sm">Only the stores you tick can see this RFQ. Up to {MAX} stores.</p>
		<label class="inp"><span class="sr-only">Search stores</span><input type="search" placeholder="Search stores by name" bind:value={q} oninput={typed} maxlength="80" /></label>
		{#if error}<p class="err">{error}</p>{/if}
		<ul class="rq-files" aria-busy={loading}>
			{#each results as s (s.slug)}
				<li>
					<label class="chk" style="flex:1;min-width:0"><input type="checkbox" checked={selected.includes(s.slug)} disabled={!selected.includes(s.slug) && selected.length >= MAX} onchange={() => toggle(s.slug)} /><span class="bx" aria-hidden="true"></span><span class="name">{s.name}</span></label>
					<span class="muted xs">{countryOf(s.country)}</span>
				</li>
			{:else}
				<li class="muted">{loading ? 'Searching...' : 'No stores found.'}</li>
			{/each}
		</ul>
	</div>
	<footer>
		<span class="muted sm" style="margin-right:auto;align-self:center">{selected.length} selected</span>
		<Button onclick={() => (open = false)}>Done</Button>
	</footer>
</Dialog>
