<script lang="ts">
	import type { Snippet } from 'svelte';
	let { id, n, title, children }: { id: string; n: number; title: string; children: Snippet } = $props();
</script>

<section {id} aria-labelledby="{id}-h">
	<h2 id="{id}-h" tabindex="-1"><span class="m6-num" aria-hidden="true">{n}</span>{title}</h2>
	{@render children()}
</section>
