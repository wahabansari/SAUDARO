<script lang="ts">
	import ShieldCheck from 'phosphor-svelte/lib/ShieldCheck';
	import Dialog from '$lib/ui/rfq/Dialog.svelte';
	import Button from '$lib/ui/Button.svelte';
	import CodeInput from './CodeInput.svelte';
	import { ApiFail, describe } from '$lib/rfq/client';
	import { stepUp, finishStepUp } from '$lib/security/stepup.svelte';

	let code = $state('');
	let busy = $state(false);
	let error = $state<string | null>(null);
	let open = $state(false);

	$effect(() => {
		open = stepUp.open;
		if (stepUp.open) {
			code = '';
			error = null;
		}
	});

	async function submit(value = code) {
		if (busy || value.length !== 6) return;
		busy = true;
		error = null;
		try {
			// Not `call`: a wrong code must not open this prompt again.
			const res = await fetch('/api/v1/security/mfa/verify', {
				method: 'POST',
				headers: { 'content-type': 'application/json' },
				body: JSON.stringify({ code: value })
			});
			if (!res.ok) {
				const payload = (await res.json().catch(() => null)) as { error?: { code?: string; message?: string; retry_after?: number } } | null;
				throw new ApiFail(res.status, payload?.error?.code ?? 'REQUEST_FAILED', payload?.error?.message ?? 'That code did not work.', {}, null, payload?.error?.retry_after ?? null);
			}
			finishStepUp(true);
		} catch (e) {
			error = describe(e);
			code = '';
		} finally {
			busy = false;
		}
	}
</script>

<Dialog bind:open title="Confirm it is you" {busy} onclose={() => finishStepUp(false)}>
	<form onsubmit={(e) => { e.preventDefault(); void submit(); }}>
		<div class="body">
			<p class="muted"><ShieldCheck size={18} weight="duotone" aria-hidden="true" /> Enter the 6-digit code from your authenticator app.</p>
			<CodeInput bind:value={code} {error} disabled={busy} onComplete={(c) => void submit(c)} />
		</div>
		<footer>
			<Button variant="outline" onclick={() => finishStepUp(false)} disabled={busy}>Cancel</Button>
			<Button type="submit" loading={busy} disabled={code.length !== 6}>Confirm</Button>
		</footer>
	</form>
</Dialog>
