<script lang="ts">
	import { enhance } from '$app/forms';
	import FormField from '$lib/ui/rfq/FormField.svelte';
	import Dialog from '$lib/ui/rfq/Dialog.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import Button from '$lib/ui/Button.svelte';
	import { ApiFail, call, describe, type FieldErrors } from '$lib/rfq/client';
	import { toasts } from '$lib/market/state.svelte';

	let current = $state('');
	let next = $state('');
	let again = $state('');
	let busy = $state(false);
	let errors = $state<FieldErrors>({});
	let banner = $state<string | null>(null);
	let confirm = $state(false);
	const score = $derived([/.{12,}/, /[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9]/].filter((r) => r.test(next)).length);

	async function change() {
		if (busy) return;
		errors = {};
		banner = null;
		if (!current) return void (errors = { current_password: 'Enter your current password.' });
		if (next.length < 12) return void (errors = { new_password: 'Use at least 12 characters.' });
		if (next !== again) return void (errors = { again: 'The two passwords do not match.' });
		busy = true;
		try {
			await call('POST', 'auth/change-password', { current_password: current, new_password: next });
			current = next = again = '';
			toasts.push('Password changed. Other devices were signed out.');
		} catch (e) {
			if (e instanceof ApiFail) errors = e.fields;
			banner = describe(e);
			current = '';
		} finally {
			busy = false;
		}
	}
</script>

<div class="col" style="gap:20px">
	<section class="card ac-card">
		<h2>Change password</h2>
		<form class="col" style="gap:16px" onsubmit={(e) => { e.preventDefault(); void change(); }} novalidate>
			{#if banner}<Alert variant="error">{banner}</Alert>{/if}
			<FormField label="Current password" error={errors.current_password}>{#snippet children({ id, invalid })}<div class="inp" class:bad={invalid}><input {id} type="password" autocomplete="current-password" bind:value={current} /></div>{/snippet}</FormField>
			<FormField label="New password" error={errors.new_password} hint="At least 12 characters. A passphrase works well.">{#snippet children({ id, invalid })}<div class="inp" class:bad={invalid}><input {id} type="password" autocomplete="new-password" bind:value={next} /></div>{/snippet}</FormField>
			{#if next}<div class="rq-progress" style="display:block" role="img" aria-label="Password strength {score} of 5"><i style="width:{score * 20}%"></i></div>{/if}
			<FormField label="Repeat new password" error={errors.again}>{#snippet children({ id, invalid })}<div class="inp" class:bad={invalid}><input {id} type="password" autocomplete="new-password" bind:value={again} /></div>{/snippet}</FormField>
			<div class="row g8" style="justify-content:flex-end"><Button type="submit" loading={busy}>Change password</Button></div>
		</form>
	</section>
	<section class="card ac-card">
		<h2>Sessions</h2>
		<p class="muted sm">Signed in somewhere you do not recognise? Sign out everywhere, then change your password.</p>
		<div><Button variant="outline" onclick={() => (confirm = true)}>Sign out of all devices</Button></div>
	</section>
</div>

<Dialog bind:open={confirm} title="Sign out of all devices?">
	<div class="body"><p>You will be signed out here too and need to sign in again.</p></div>
	<form method="POST" action="/account/profile?/logoutAll" use:enhance>
		<footer><Button variant="outline" onclick={() => (confirm = false)}>Cancel</Button><Button type="submit">Sign out everywhere</Button></footer>
	</form>
</Dialog>
