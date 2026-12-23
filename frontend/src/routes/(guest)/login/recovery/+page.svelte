<script lang="ts">
	import { enhance } from '$app/forms';
	import AuthLayout from '$lib/ui/AuthLayout.svelte';
	import Field from '$lib/ui/Field.svelte';
	import PasswordField from '$lib/ui/PasswordField.svelte';
	import Button from '$lib/ui/Button.svelte';
	import Alert from '$lib/ui/Alert.svelte';

	let { form } = $props();
	let email = $state(form?.email ?? '');
	let password = $state('');
	let code = $state('');
	let busy = $state(false);
	const errs = $derived(form?.fieldErrors ?? {});
</script>

<svelte:head><title>Use a recovery code · Saudaro</title></svelte:head>

<AuthLayout>
	<h1>Use a recovery code</h1>
	<p class="sub">Lost your phone? Enter your email, password and one unused recovery code. The old authenticator is removed and you set up a new one.</p>
	{#if form?.message && !Object.keys(errs).length}<Alert variant="error">{form.message}</Alert>{/if}
	<form
		method="POST"
		action="?/recover"
		novalidate
		use:enhance={() => {
			busy = true;
			return async ({ update }) => {
				await update({ reset: false });
				busy = false;
				password = '';
			};
		}}
	>
		<Field label="Email" name="email" type="email" bind:value={email} error={errs.email ?? null} autocomplete="username" required />
		<PasswordField label="Password" name="password" bind:value={password} error={errs.password ?? null} autocomplete="current-password" />
		<Field label="Recovery code" name="code" bind:value={code} error={errs.code ?? null} placeholder="XXXX-XXXX-XXXX" autocomplete="off" required />
		<Button type="submit" size="lg" full loading={busy}>Continue</Button>
	</form>
	<p class="alt"><a href="/login">Back to sign in</a></p>
</AuthLayout>

<style>
	h1 { font-size: 30px; line-height: 1.2; }
	.sub { color: var(--muted); margin: 6px 0 22px; }
	form { display: flex; flex-direction: column; gap: 16px; }
	.alt { margin: 16px 0 0; text-align: center; font-size: 14px; }
</style>
