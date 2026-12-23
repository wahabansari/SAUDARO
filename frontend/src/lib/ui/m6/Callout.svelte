<script lang="ts">
	import type { Snippet } from 'svelte';
	import Info from 'phosphor-svelte/lib/Info';
	import Lightbulb from 'phosphor-svelte/lib/Lightbulb';
	import Warning from 'phosphor-svelte/lib/Warning';

	let { tone = 'info', title, children }: { tone?: 'info' | 'tip' | 'warning'; title?: string; children: Snippet } = $props();
	const label = $derived(title ?? (tone === 'tip' ? 'Tip' : tone === 'warning' ? 'Warning' : 'Note'));
</script>

<div class="m6-call {tone}" role="note">
	<span aria-hidden="true">
		{#if tone === 'tip'}<Lightbulb size={20} weight="duotone" />{:else if tone === 'warning'}<Warning size={20} weight="duotone" />{:else}<Info size={20} weight="duotone" />{/if}
	</span>
	<div><div class="t">{label}</div>{@render children()}</div>
</div>
