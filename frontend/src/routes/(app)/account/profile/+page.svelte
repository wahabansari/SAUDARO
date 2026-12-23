<script lang="ts">
	import { enhance } from '$app/forms';
	import Button from '$lib/ui/Button.svelte';
	import Logo from '$lib/ui/Logo.svelte';
	let { data } = $props();
</script>

<svelte:head><title>Account · Saudaro</title></svelte:head>

<header><Logo /></header>
<main id="main">
	<h1>Welcome, {data.me.profile.full_name}</h1>
	<p>{data.me.company?.legal_name ?? 'No company'} · {data.me.role ?? ''}</p>
	<p class="note">The account pages (profile, company, notifications, security, team) are the next step.</p>
	<form method="POST" action="?/logout" use:enhance><Button type="submit" variant="outline">Sign out</Button></form>
</main>

<style>
	header {
		padding: 20px 32px;
		border-bottom: 1px solid var(--line);
	}
	main {
		max-width: 640px;
		margin: 48px auto;
		padding: 0 20px;
		display: flex;
		flex-direction: column;
		gap: 12px;
		align-items: flex-start;
	}
	.note {
		color: var(--muted);
	}
</style>
