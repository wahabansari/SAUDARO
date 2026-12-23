<script lang="ts">
	import StaticGuide from '$lib/ui/m6/StaticGuide.svelte';
	import { documents as doc } from '$lib/content/guides/documents';
	let { data } = $props();
</script>

<StaticGuide {doc} site={data.site} />
