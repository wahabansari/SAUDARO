<script lang="ts">
	import Accordion from '$lib/ui/Accordion.svelte';
	/** Questions as an accordion (Bits UI). Answers are plain text. */
	let { items }: { items: Array<{ q: string; a: string }>; group?: string } = $props();
</script>

<Accordion {items} />
