<script lang="ts">
	import Dialog from '$lib/ui/rfq/Dialog.svelte';
	import Button from '$lib/ui/Button.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import { call, ApiFail } from '$lib/rfq/client';
	import { reauth } from '$lib/orders/reauth.svelte';

	let password = $state('');
	let busy = $state(false);
	let error = $state<string | null>(null);
	let locked = $state<number | null>(null);
	const id = $props.id();

	async function confirm(e: SubmitEvent) {
		e.preventDefault();
		if (busy || !password) return;
		busy = true;
		error = null;
		const sent = password;
		password = ''; // never kept after the call
		try {
			await call('POST', 'me/reauth', { password: sent });
			await reauth.done();
		} catch (err) {
			if (err instanceof ApiFail && err.status === 429) {
				locked = err.retryAfter;
				error = `Too many wrong tries. Try again in ${err.retryAfter ? Math.ceil(err.retryAfter / 60) : 15} minutes.`;
			} else if (err instanceof ApiFail && err.status === 403) error = 'That password is not right.';
			else error = err instanceof ApiFail ? err.message : 'Something went wrong. Please try again.';
		} finally {
			busy = false;
		}
	}
</script>

<Dialog bind:open={reauth.open} title="Confirm your password" {busy} onclose={() => { password = ''; error = null; reauth.cancel(); }}>
	<form onsubmit={confirm}>
		<div class="body">
			{#if error}<Alert variant="error">{error}</Alert>{/if}
			<p>Confirm your password to continue. Saudaro asks again before it shows or changes payment details.</p>
			<label class="lbl" for="{id}-p">Password</label>
			<div class="inp"><input id="{id}-p" type="password" autocomplete="current-password" bind:value={password} disabled={locked !== null} required /></div>
		</div>
		<footer>
			<Button variant="outline" onclick={() => { reauth.cancel(); }} disabled={busy}>Cancel</Button>
			<Button type="submit" loading={busy} disabled={!password || locked !== null}>Confirm</Button>
		</footer>
	</form>
</Dialog>
