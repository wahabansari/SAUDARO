<script lang="ts">
	import { enhance } from '$app/forms';
	import { onMount } from 'svelte';
	import AuthLayout from '$lib/ui/AuthLayout.svelte';
	import Field from '$lib/ui/Field.svelte';
	import PasswordField from '$lib/ui/PasswordField.svelte';
	import Button from '$lib/ui/Button.svelte';
	import Alert from '$lib/ui/Alert.svelte';

	let { data, form } = $props();
	let fullName = $state('');
	let password = $state('');
	let terms = $state(false);
	let busy = $state(false);
	let kept = $state('');
	onMount(() => {
		kept = data.token;
		if (location.search) history.replaceState(history.state, '', location.pathname);
	});
	const err = (n: string) => form?.fieldErrors?.[n] ?? null;
	const preview = $derived('preview' in data ? data.preview : null);
</script>

<svelte:head>
	<title>Join your team · Saudaro</title>
	<meta name="robots" content="noindex" />
</svelte:head>

<AuthLayout>
	{#if data.gone}
		<h1>This invitation is no longer valid</h1>
		<p class="sub">It may have expired, been used or been cancelled. Ask your team owner to send a new one.</p>
		<Button href="/login" size="lg" full>Go to sign in</Button>
	{:else if 'limited' in data && data.limited}
		<h1>Please wait a moment</h1>
		<p class="sub">{data.limited}</p>
	{:else if preview}
		<h1>Join {preview.company_name}</h1>
		<p class="sub">
			You were invited as <strong>{preview.role}</strong> with <strong>{preview.email}</strong>.
		</p>
		{#if form?.message && !Object.keys(form.fieldErrors ?? {}).length}
			<Alert variant="error">{form.message}</Alert>
		{/if}
		<form method="POST" novalidate use:enhance={() => { busy = true; return async ({ update }) => { await update({ reset: false }); busy = false; password = ''; }; }}>
			<input type="hidden" name="token" value={kept || data.token} />
			<input type="hidden" name="exists" value={preview.account_exists ? '1' : '0'} />
			{#if !preview.account_exists}
				<Field label="Full name" name="fullName" bind:value={fullName} error={err('fullName')} autocomplete="name" required />
				<PasswordField label="Password" name="password" bind:value={password} error={err('password')} autocomplete="new-password" hint="At least 12 characters." meter />
				<label class="terms">
					<input type="checkbox" name="terms" bind:checked={terms} />
					<span>I agree to the <a href="/terms" target="_blank" rel="noopener">Terms</a> and <a href="/privacy" target="_blank" rel="noopener">Privacy Policy</a>.</span>
				</label>
				{#if err('terms')}<p class="err">{err('terms')}</p>{/if}
			{:else}
				<p class="sub">You already have a Saudaro account. Join the team with one click.</p>
			{/if}
			<Button type="submit" size="lg" full loading={busy}>Join the team</Button>
		</form>
	{/if}
</AuthLayout>

<style>
	h1 {
		font-size: 28px;
		line-height: 1.2;
		overflow-wrap: anywhere;
	}
	.sub {
		color: var(--muted);
		margin: 6px 0 22px;
		overflow-wrap: anywhere;
	}
	form {
		display: flex;
		flex-direction: column;
		gap: 10px;
	}
	.terms {
		display: flex;
		gap: 10px;
		font-size: 13px;
		min-height: 44px;
		align-items: center;
	}
	.err {
		color: var(--bad);
		font-size: 12px;
	}
	:global(.alert) {
		margin-bottom: 14px;
	}
</style>
