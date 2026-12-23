<script lang="ts">
	import { page } from '$app/state';
	import Logo from '$lib/ui/Logo.svelte';
	import Button from '$lib/ui/Button.svelte';
	const status = $derived(page.status);
	const rid = $derived(page.error?.requestId ?? null);
	const text = $derived(
		status === 404 ? ['Page not found', 'The page you are looking for may have moved or no longer exists.']
		: status === 403 ? ['You cannot open this page', 'Your account does not have access to this page.']
		: status === 503 ? ['We are having trouble right now', 'Saudaro could not reach its servers. This is usually brief. Please try again in a minute.']
		: status === 429 ? ['Too many requests', 'Try again in a moment.']
		: ['Something went wrong', 'We could not load this page. Try again, and if it keeps happening, contact support.']
	);
</script>

<svelte:head><title>{text[0]} · Saudaro</title><meta name="robots" content="noindex" /></svelte:head>

<header style="padding:20px 32px;border-bottom:1px solid var(--line)"><Logo /></header>
<main id="main" class="m6-err">
	<p class="big" aria-hidden="true">{status}</p>
	<h1>{text[0]}</h1>
	<p class="muted">{text[1]}</p>
	{#if rid}<small style="color:var(--muted)">Reference: {rid}</small>{/if}
	<div class="acts">
		{#if status === 404}<Button href="/">Go to home</Button><Button variant="outline" href="/catalog">Browse products</Button>
		{:else if status === 403}<Button href="/">Go to home</Button><Button variant="outline" href="/login">Sign in</Button>
		{:else if status === 429 || status === 503}<Button onclick={() => location.reload()}>Try again</Button>
		{:else}<Button onclick={() => location.reload()}>Try again</Button><Button variant="outline" href={`/contact?topic=bug${rid && /^(req_[A-Za-z0-9]{4,32}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$/.test(rid) ? `&error=${rid}` : ''}`}>Contact support</Button>{/if}
	</div>
</main>
