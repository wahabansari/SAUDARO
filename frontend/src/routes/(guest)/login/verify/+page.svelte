<script lang="ts">
	import { tick } from 'svelte';
	import { enhance } from '$app/forms';
	import AuthLayout from '$lib/ui/AuthLayout.svelte';
	import Button from '$lib/ui/Button.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import CodeInput from '$lib/ui/security/CodeInput.svelte';
	import ShieldCheck from 'phosphor-svelte/lib/ShieldCheck';

	let { form } = $props();
	let code = $state('');
	let busy = $state(false);
	let formEl = $state<HTMLFormElement>();
	let wait = $state(0);
	let timer: ReturnType<typeof setInterval> | undefined;

	$effect(() => {
		clearInterval(timer);
		wait = form?.retryAfter && form?.code !== 'MFA_CODE_INVALID' ? Number(form.retryAfter) : 0;
		if (wait > 0) timer = setInterval(() => { wait = Math.max(0, wait - 1); if (wait === 0) clearInterval(timer); }, 1000);
		return () => clearInterval(timer);
	});
	const minutes = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
</script>

<svelte:head><title>Enter your code · Saudaro</title></svelte:head>

<AuthLayout>
	<h1>Two-step verification</h1>
	<p class="sub"><ShieldCheck size={18} weight="duotone" aria-hidden="true" /> Enter the 6-digit code from your authenticator app.</p>

	{#if wait > 0}
		<Alert variant="error">Too many wrong codes. Try again in {minutes(wait)}. We sent you an email.</Alert>
	{/if}
	<form
		bind:this={formEl}
		method="POST"
		action="?/verify"
		use:enhance={() => {
			busy = true;
			return async ({ update }) => {
				await update({ reset: false });
				busy = false;
				code = '';
			};
		}}
	>
		<input type="hidden" name="code" value={code} />
		<CodeInput bind:value={code} error={wait > 0 ? null : (form?.message ?? null)} disabled={busy || wait > 0} onComplete={async () => { await tick(); formEl?.requestSubmit(); }} />
		<Button type="submit" size="lg" full loading={busy} disabled={code.length !== 6 || wait > 0}>Verify</Button>
	</form>
	<p class="alt"><a href="/login/recovery">Use a recovery code instead</a></p>
	<p class="alt"><a href="/login">Back to sign in</a></p>
</AuthLayout>

<style>
	h1 { font-size: 30px; line-height: 1.2; }
	.sub { color: var(--muted); margin: 6px 0 22px; display: flex; gap: 8px; align-items: flex-start; }
	form { display: flex; flex-direction: column; gap: 18px; }
	.alt { margin: 16px 0 0; text-align: center; font-size: 14px; color: var(--muted); }
</style>
