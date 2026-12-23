<script lang="ts">
	import { enhance } from '$app/forms';
	import { onMount } from 'svelte';
	import AuthLayout from '$lib/ui/AuthLayout.svelte';
	import PasswordField from '$lib/ui/PasswordField.svelte';
	import Button from '$lib/ui/Button.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import { fieldErrors, resetSchema } from '$lib/schemas/auth';

	let { data, form } = $props();
	let password = $state('');
	let confirm = $state('');
	let busy = $state(false);
	let errors = $state<Record<string, string>>({});
	// The link token is kept in memory and a hidden field, and removed from the address bar at once.
	const token = $derived(form?.token || data.token);
	let kept = $state('');
	onMount(() => {
		kept = data.token;
		if (location.search) history.replaceState(history.state, '', location.pathname);
	});
	const err = (n: string) => errors[n] ?? form?.fieldErrors?.[n] ?? null;
	const expired = $derived(form?.expired || (!token && !kept));
</script>

<svelte:head>
	<title>Choose a new password · Saudaro</title>
	<meta name="robots" content="noindex" />
</svelte:head>

<AuthLayout>
	{#if expired}
		<h1>This link has expired</h1>
		<p class="sub">Reset links work once and only for a short time. Ask for a new one and we will email it to you.</p>
		<Button href="/forgot-password" size="lg" full>Send me a new link</Button>
	{:else}
		<h1>Choose a new password</h1>
		<p class="sub">Use at least 12 characters. A long phrase works well.</p>
		{#if form?.message && !form.fieldErrors?.password && !form.fieldErrors?.confirm}
			<Alert variant="error">{form.message}</Alert>
		{/if}
		<form
			method="POST"
			novalidate
			use:enhance={({ cancel }) => {
				const r = resetSchema.safeParse({ password, confirm });
				errors = r.success ? {} : fieldErrors(r.error);
				if (!r.success) {
					cancel();
					queueMicrotask(() => document.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus());
					return;
				}
				busy = true;
				return async ({ update }) => {
					await update({ reset: false });
					busy = false;
				};
			}}
		>
			<input type="hidden" name="token" value={kept || token} />
			<PasswordField label="New password" name="password" bind:value={password} error={err('password')} autocomplete="new-password" hint="At least 12 characters." meter />
			<PasswordField label="Confirm new password" name="confirm" bind:value={confirm} error={err('confirm')} autocomplete="new-password" />
			<Button type="submit" size="lg" full loading={busy}>Save new password</Button>
		</form>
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
		gap: 6px;
	}
	:global(.alert) {
		margin-bottom: 14px;
	}
</style>
