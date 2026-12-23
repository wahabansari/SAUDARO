<script lang="ts">
	import Dialog from '$lib/ui/rfq/Dialog.svelte';
	import { gate, toasts } from '$lib/market/state.svelte';

	let { open = $bindable(false), targetType, targetId, signedIn }: { open: boolean; targetType: 'product' | 'store' | 'review'; targetId: string; signedIn: boolean } = $props();
	const REASONS: Array<[string, string]> = [
		['spam', 'Spam or misleading'], ['fake', 'Looks fake'], ['offensive', 'Offensive content'],
		['wrong_info', 'Wrong information'], ['ip_violation', 'Uses my brand or content'], ['other', 'Something else']
	];
	let reason = $state('');
	let note = $state('');
	let busy = $state(false);
	let error = $state('');

	$effect(() => {
		if (open && !signedIn) {
			open = false;
			gate.show('to report this listing');
		}
	});
	async function submit(e: SubmitEvent) {
		e.preventDefault();
		if (!reason) return void (error = 'Choose a reason.');
		busy = true;
		error = '';
		try {
			const res = await fetch('/api/v1/reports', {
				method: 'POST',
				headers: { origin: location.origin, 'content-type': 'application/json' },
				body: JSON.stringify({ target_type: targetType, target_id: targetId, reason, note: note.trim() || null })
			});
			if (!res.ok) {
				const body = await res.json().catch(() => null);
				throw new Error(body?.error?.message ?? 'Something went wrong. Please try again.');
			}
			open = false;
			reason = '';
			note = '';
			toasts.push('Thanks, we will review it');
		} catch (err) {
			error = err instanceof Error ? err.message : 'Something went wrong. Please try again.';
		} finally {
			busy = false;
		}
	}
</script>

<Dialog bind:open title="Report this {targetType}" {busy}>
	<form onsubmit={submit} novalidate style="display:contents">
		<div class="body">
			<div class="m6-f"><span id="rep-l">Reason <i style="color:var(--bad)">*</i></span>
				<select aria-labelledby="rep-l" bind:value={reason} aria-invalid={error ? 'true' : undefined}><option value="" disabled>Choose a reason</option>{#each REASONS as [v, l] (v)}<option value={v}>{l}</option>{/each}</select></div>
			<label class="fld"><span class="lbl">Note <em>(optional)</em></span>
				<span class="inp ta"><textarea bind:value={note} maxlength="500" rows="3" placeholder="Tell us what looks wrong"></textarea></span>
				<span class="hint">{500 - note.length} characters left</span></label>
			{#if error}<p class="err" role="alert">{error}</p>{/if}
		</div>
		<footer><button type="button" class="btn btn-t" disabled={busy} onclick={() => (open = false)}>Cancel</button><button class="btn btn-p" type="submit" disabled={busy}>{busy ? 'Sending…' : 'Send report'}</button></footer>
	</form>
</Dialog>
