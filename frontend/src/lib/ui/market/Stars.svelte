<script lang="ts">
	import Star from 'phosphor-svelte/lib/Star';
	let { avg, count }: { avg: string | null; count: number } = $props();
</script>

{#if avg !== null && count > 0}
	<span class="row g6" style="display:inline-flex" title="{avg} out of 5 from {count} reviews">
		<Star size={15} weight="fill" color="#E8A317" aria-hidden="true" /><b>{Number(avg).toFixed(1)}</b>
		<span class="muted">({count})</span>
	</span>
{/if}
