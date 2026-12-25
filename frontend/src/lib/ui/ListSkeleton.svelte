<script lang="ts">
	/** Placeholder shown while a tab or filter loads, so the page does not jump. */
	let { kind = 'cards', count = 4 }: { kind?: 'cards' | 'rows'; count?: number } = $props();
</script>

<div aria-busy="true" aria-label="Loading">
	{#if kind === 'cards'}
		<div class="sk-grid">{#each Array.from({ length: count }, (_, n) => n) as n (n)}<div class="sk-card"><i class="im"></i><i class="l1"></i><i class="l2"></i></div>{/each}</div>
	{:else}
		{#each Array.from({ length: count }, (_, n) => n) as n (n)}<div class="sk-row"><i class="a"></i><span class="b"><i></i><i></i></span></div>{/each}
	{/if}
</div>
