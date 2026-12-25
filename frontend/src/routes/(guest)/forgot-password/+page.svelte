<script lang="ts">
	import { enhance } from '$app/forms';
	import AuthLayout from '$lib/ui/AuthLayout.svelte';
	import Field from '$lib/ui/Field.svelte';
	import Button from '$lib/ui/Button.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import EnvelopeSimple from 'phosphor-svelte/lib/EnvelopeSimple';
	import ArrowLeft from 'phosphor-svelte/lib/ArrowLeft';
	import { fieldErrors, forgotSchema } from '$lib/schemas/auth';

	let { form } = $props();
	let email = $state(form?.email ?? '');
	let busy = $state(false);
	let error = $state<string | null>(null);
	let cooldown = $state(0);
	let timer: ReturnType<typeof setInterval> | undefined;

	$effect(() => {
		if (form?.sent) startCooldown();
		return () => clearInterval(timer);
	});
	function startCooldown() {
		clearInterval(timer);
		cooldown = 60;
		timer = setInterval(() => {
			cooldown = Math.max(0, cooldown - 1);
			if (cooldown === 0) clearInterval(timer);
		}, 1000);
	}
</script>

<svelte:head><title>Reset your password · Saudaro</title></svelte:head>

<AuthLayout>
	<h1>Forgot your password?</h1>
	<p class="sub">Enter your email and we will send you a link to choose a new one.</p>

	{#if form?.sent}
		<Alert variant="success">If an account exists for {form.email}, we have sent a link. Check your inbox.</Alert>
	{:else if form?.message && !form.fieldErrors?.email}
		<Alert variant="error">{form.message}</Alert>
	{/if}

	<form
		method="POST"
		novalidate
		use:enhance={({ cancel }) => {
			const r = forgotSchema.safeParse({ email });
			error = r.success ? null : (fieldErrors(r.error).email ?? null);
			if (!r.success || cooldown > 0) return cancel();
			busy = true;
			return async ({ update }) => {
				await update({ reset: false });
				busy = false;
			};
		}}
	>
		<Field
			label="Email"
			name="email"
			type="email"
			bind:value={email}
			error={error ?? form?.fieldErrors?.email ?? null}
			placeholder="you@company.com"
			autocomplete="email"
			inputmode="email"
			enterkeyhint="send"
			required
		>
			{#snippet icon()}<EnvelopeSimple size={20} weight="duotone" />{/snippet}
		</Field>
		<Button type="submit" size="lg" full loading={busy} disabled={cooldown > 0}>
			{cooldown > 0 ? `Send again in ${cooldown}s` : form?.sent ? 'Send the link again' : 'Send reset link'}
		</Button>
	</form>
	<p class="alt"><a href="/login"><ArrowLeft size={14} weight="duotone" /> Back to sign in</a></p>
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
	.alt a {
		display: inline-flex;
		align-items: center;
		gap: 6px;
	}
</style>
