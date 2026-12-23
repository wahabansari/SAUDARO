<script lang="ts">
	let { trail, current }: { trail: Array<[string, string]>; current: string } = $props();
</script>

<nav class="crumbs" aria-label="Breadcrumb">
	<a href="/">Home</a>
	{#each trail as [label, href] (href)}<a {href}>{label}</a>{/each}
	<span aria-current="page">{current}</span>
</nav>
