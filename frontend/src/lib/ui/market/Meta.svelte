<script lang="ts">
	import { page } from '$app/state';
	import { seo, type Seo } from '$lib/market/seo';
	let { title, description, image = null, noindex = false, canonical }: Seo = $props();
	const s = $derived(seo({ title: `${title}`, description }));
	const url = $derived(canonical ?? page.url.origin + page.url.pathname);
</script>

<svelte:head>
	<title>{s.title} · Saudaro</title>
	<meta name="description" content={s.description} />
	<link rel="canonical" href={url} />
	{#if noindex}<meta name="robots" content="noindex, follow" />{/if}
	<meta property="og:type" content="website" />
	<meta property="og:title" content={s.title} />
	<meta property="og:description" content={s.description} />
	<meta property="og:url" content={url} />
	{#if image}<meta property="og:image" content={image} />{/if}
	<meta name="twitter:card" content={image ? 'summary_large_image' : 'summary'} />
</svelte:head>
