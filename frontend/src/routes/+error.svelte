<script lang="ts">
	import { page } from '$app/state';
	import Logo from '$lib/ui/Logo.svelte';
	import Button from '$lib/ui/Button.svelte';
	const missing = $derived(page.status === 404);
</script>

<svelte:head><title>{missing ? 'Page not found' : 'Something went wrong'} · Saudaro</title></svelte:head>

<header><Logo /></header>
<main id="main">
	<p class="code">{page.status}</p>
	<h1>{missing ? 'We could not find that page' : 'Something went wrong on our side'}</h1>
	<p class="sub">
		{missing
			? 'The link may be old or mistyped. Head back and try again.'
			: 'Please try again in a moment. If it keeps happening, contact support.'}
	</p>
	{#if !missing && page.error?.requestId}<small>Reference: {page.error.requestId}</small>{/if}
	<div class="actions">
		<Button href="/">Go to home</Button>
		{#if !missing}<Button variant="outline" onclick={() => location.reload()}>Try again</Button>{/if}
	</div>
</main>

<style>
	header {
		padding: 20px 32px;
		border-bottom: 1px solid var(--line);
	}
	main {
		max-width: 560px;
		margin: 12vh auto 0;
		padding: 0 20px;
		display: flex;
		flex-direction: column;
		gap: 12px;
		align-items: flex-start;
	}
	.code {
		font-size: 14px;
		font-weight: 600;
		color: var(--brand);
	}
	h1 {
		font-size: 30px;
		line-height: 1.2;
	}
	.sub {
		color: var(--muted);
	}
	.actions {
		display: flex;
		gap: 10px;
		margin-top: 12px;
	}
</style>
