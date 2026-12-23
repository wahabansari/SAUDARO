<script lang="ts">
	import { enhance } from '$app/forms';
	import { onMount } from 'svelte';
	import AuthLayout from '$lib/ui/AuthLayout.svelte';
	import Field from '$lib/ui/Field.svelte';
	import Button from '$lib/ui/Button.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import EnvelopeSimple from 'phosphor-svelte/lib/EnvelopeSimple';

	let { data, form } = $props();
	let busy = $state(false);
	let email = $state('');
	let kept = $state('');
	onMount(() => {
		kept = data.token;
		if (location.search) history.replaceState(history.state, '', location.pathname);
	});
	const hasLink = $derived(!form?.expired && !!(kept || data.token));
</script>

<svelte:head>
	<title>Confirm your email · Saudaro</title>
	<meta name="robots" content="noindex" />
</svelte:head>

<AuthLayout>
	{#if hasLink}
		<h1>Confirm your email</h1>
		<p class="sub">One last step. Confirm your address to finish creating your account.</p>
		<form method="POST" action="?/confirm" use:enhance={() => { busy = true; return async ({ update }) => { await update({ reset: false }); busy = false; }; }}>
			<input type="hidden" name="token" value={kept || data.token} />
			<Button type="submit" size="lg" full loading={busy}>Confirm my email</Button>
		</form>
	{:else}
		<h1>{form?.expired ? 'This link has expired' : 'Check your inbox'}</h1>
		<p class="sub">
			{form?.expired
				? 'Confirmation links work once and only for a short time. Enter your email and we will send a new one.'
				: 'Open the link in the email we sent you to confirm your address. Nothing arrived? Enter your email and we will send it again.'}
		</p>
		{#if form?.resent}
			<Alert variant="success">If that account needs it, a new link is on its way to {form.email}.</Alert>
		{:else if form?.message}
			<Alert variant="error">{form.message}</Alert>
		{/if}
		<form method="POST" action="?/resend" novalidate use:enhance={() => { busy = true; return async ({ update }) => { await update({ reset: false }); busy = false; }; }}>
			<Field label="Email" name="email" type="email" bind:value={email} error={form?.fieldErrors?.email ?? null} autocomplete="email" inputmode="email" placeholder="you@company.com" required>
				{#snippet icon()}<EnvelopeSimple size={20} weight="duotone" />{/snippet}
			</Field>
			<Button type="submit" size="lg" full loading={busy}>Send the link again</Button>
		</form>
		<p class="alt"><a href="/login">Back to sign in</a></p>
	{/if}
</AuthLayout>

<style>
	h1 {
		font-size: 30px;
		line-height: 1.2;
	}
	.sub {
		color: var(--muted);
		margin: 6px 0 22px;
	}
	form {
		display: flex;
		flex-direction: column;
		gap: 10px;
	}
	:global(.alert) {
		margin-bottom: 14px;
	}
	.alt {
		margin-top: 22px;
		text-align: center;
		font-size: 13px;
	}
</style>
