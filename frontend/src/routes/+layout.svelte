<script lang="ts">
	import '@fontsource-variable/inter';
	import '$lib/styles/tokens.css';
	import '$lib/styles/base.css';
	import '$lib/styles/m6.css';
	import '$lib/styles/design.css';
	import SiteLoader from '$lib/ui/SiteLoader.svelte';
	let { children } = $props();
</script>

<SiteLoader />
<a class="skip" href="#main">Skip to content</a>
{@render children()}
