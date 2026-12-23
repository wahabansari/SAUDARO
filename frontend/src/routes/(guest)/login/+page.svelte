<script lang="ts">
	import { enhance } from '$app/forms';
	import AuthLayout from '$lib/ui/AuthLayout.svelte';
	import Field from '$lib/ui/Field.svelte';
	import PasswordField from '$lib/ui/PasswordField.svelte';
	import Button from '$lib/ui/Button.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import EnvelopeSimple from 'phosphor-svelte/lib/EnvelopeSimple';
	import { fieldErrors, loginSchema } from '$lib/schemas/auth';

	let { data, form } = $props();
	let email = $state(form?.email ?? '');
	let password = $state('');
	let keep = $state(true);
	let busy = $state(false);
	let errors = $state<Record<string, string>>({});
	let passwordEl = $state<HTMLInputElement | null>(null);
	let emailEl = $state<HTMLInputElement | null>(null);
	let wait = $state(0);
	let timer: ReturnType<typeof setInterval> | undefined;

	const serverErrors = $derived(form?.fieldErrors ?? {});
	const shown = (name: string) => errors[name] ?? serverErrors[name] ?? null;

	$effect(() => {
		clearInterval(timer);
		wait = form?.code === 'AUTH_RATE_LIMITED' ? Number(form?.retryAfter ?? 0) : 0;
		if (wait > 0) {
			timer = setInterval(() => {
				wait = Math.max(0, wait - 1);
				if (wait === 0) clearInterval(timer);
			}, 1000);
		}
		return () => clearInterval(timer);
	});

	function check(): boolean {
		const r = loginSchema.safeParse({ email, password, keep });
		errors = r.success ? {} : fieldErrors(r.error);
		return r.success;
	}
	const minutes = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
</script>

<svelte:head><title>Sign in · Saudaro</title></svelte:head>

<AuthLayout>
	<h1>Welcome back</h1>
	<p class="sub">Sign in to your Saudaro account.</p>

	{#if data.notice === 'invite-accepted'}
		<Alert variant="success">You have joined the company. Sign in to continue.</Alert>
	{/if}
	{#if form?.resent}
		<Alert variant="success">If that account needs it, a new link is on its way to {form.email}.</Alert>
	{/if}
	{#if form?.message && !form.fieldErrors?.email && !form.fieldErrors?.password}
		<Alert variant="error">
			{form.message}
			{#if wait > 0}<br />You can try again in {minutes(wait)}.{/if}
			{#if form.requestId}<br /><small>Reference: {form.requestId}</small>{/if}
		</Alert>
	{/if}
	{#if form?.code === 'AUTH_EMAIL_NOT_VERIFIED'}
		<form method="POST" action="?/resend" use:enhance class="resend">
			<input type="hidden" name="email" value={email} />
			<Button type="submit" variant="outline" size="sm">Send the link again</Button>
		</form>
	{/if}

	<form
		method="POST"
		action="?/login"
		novalidate
		use:enhance={({ cancel }) => {
			if (!check()) {
				cancel();
				(errors.email ? emailEl : passwordEl)?.focus();
				return;
			}
			busy = true;
			return async ({ result, update }) => {
				await update({ reset: false });
				busy = false;
				password = '';
				if (result.type === 'failure') passwordEl?.focus();
			};
		}}
	>
		<Field
			label="Email"
			name="email"
			type="email"
			bind:value={email}
			bind:el={emailEl}
			error={shown('email')}
			placeholder="you@company.com"
			autocomplete="username"
			inputmode="email"
			enterkeyhint="next"
			required
			onblur={() => email && check()}
		>
			{#snippet icon()}<EnvelopeSimple size={20} weight="duotone" />{/snippet}
		</Field>
		<PasswordField
			label="Password"
			name="password"
			bind:value={password}
			bind:el={passwordEl}
			error={shown('password')}
			placeholder="Enter your password"
			autocomplete="current-password"
		/>
		<div class="row">
			<label class="check">
				<input type="checkbox" name="keep" bind:checked={keep} />
				<span class="box" aria-hidden="true"></span>
				Keep me signed in
			</label>
			<a href="/forgot-password">Forgot password?</a>
		</div>
		<Button type="submit" size="lg" full loading={busy} disabled={wait > 0}>Sign in</Button>
	</form>

	<p class="alt">New to Saudaro? <a href="/signup">Create an account</a></p>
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
	.resend {
		margin: 10px 0 0;
	}
	:global(.alert) {
		margin-bottom: 14px;
	}
	.row {
		display: flex;
		justify-content: space-between;
		align-items: center;
		gap: 12px;
		margin: 6px 0 12px;
		font-size: 13px;
	}
	.check {
		display: inline-flex;
		align-items: center;
		gap: 10px;
		cursor: pointer;
		min-height: 44px;
	}
	.check input {
		position: absolute;
		opacity: 0;
	}
	.box {
		width: 18px;
		height: 18px;
		border-radius: 5px;
		border: 1.5px solid var(--line2);
		display: grid;
		place-items: center;
		transition:
			background-color 120ms var(--ease-std),
			border-color 120ms var(--ease-std);
	}
	.check input:checked + .box {
		background: var(--brand);
		border-color: var(--brand);
	}
	.check input:checked + .box::after {
		content: '';
		width: 9px;
		height: 5px;
		border: 2px solid #fff;
		border-top: 0;
		border-right: 0;
		transform: rotate(-45deg) translate(1px, -1px);
	}
	.check input:focus-visible + .box {
		outline: 2px solid var(--brand);
		outline-offset: 2px;
	}
	.alt {
		margin-top: 22px;
		text-align: center;
		color: var(--muted);
		font-size: 13px;
	}
</style>
