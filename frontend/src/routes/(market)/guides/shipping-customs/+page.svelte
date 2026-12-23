<script lang="ts">
	import StaticGuide from '$lib/ui/m6/StaticGuide.svelte';
	import { shipping as doc } from '$lib/content/guides/shipping';
	let { data } = $props();
</script>

<StaticGuide {doc} site={data.site} />
