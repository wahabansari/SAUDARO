<script lang="ts">
	import StaticGuide from '$lib/ui/m6/StaticGuide.svelte';
	import { tradeAssurance as doc } from '$lib/content/guides/trust';
	let { data } = $props();
</script>

<StaticGuide {doc} site={data.site} />
