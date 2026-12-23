<script lang="ts">
	import '@fontsource-variable/inter';
	import '$lib/styles/tokens.css';
	import '$lib/styles/base.css';
	let { children } = $props();
</script>

<a class="skip" href="#main">Skip to content</a>
{@render children()}
