<script lang="ts">
	import { fade, fly } from 'svelte/transition';
	import Flag from 'phosphor-svelte/lib/Flag';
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

{#if open}
	<div class="ovb" transition:fade={{ duration: 180 }} onclick={() => !busy && (open = false)} aria-hidden="true"></div>
	<form class="dlg" role="dialog" aria-modal="true" aria-labelledby="rep-t" transition:fly={{ y: 12, duration: 220 }} onsubmit={submit} novalidate>
		<div class="row g10"><span class="ic"><Flag size={20} weight="duotone" aria-hidden="true" /></span><h2 id="rep-t">Report this {targetType}</h2></div>
		<label class="fld"><span class="lbl">Reason <i>*</i></span>
			<span class="inp sel"><select bind:value={reason} aria-invalid={error ? 'true' : undefined}><option value="" disabled>Choose a reason</option>{#each REASONS as [v, l] (v)}<option value={v}>{l}</option>{/each}</select></span></label>
		<label class="fld"><span class="lbl">Note <em>(optional)</em></span>
			<span class="inp ta"><textarea bind:value={note} maxlength="500" rows="3" placeholder="Tell us what looks wrong"></textarea></span>
			<span class="hint">{500 - note.length} characters left</span></label>
		{#if error}<p class="err" role="alert">{error}</p>{/if}
		<div class="row g10" style="justify-content:flex-end"><button type="button" class="btn btn-t" disabled={busy} onclick={() => (open = false)}>Cancel</button><button class="btn btn-p" type="submit" disabled={busy}>{busy ? 'Sending…' : 'Send report'}</button></div>
	</form>
{/if}

<style>
	.ovb {
		position: fixed;
		inset: 0;
		background: rgba(11, 27, 58, 0.4);
		z-index: 200;
	}
	.dlg {
		position: fixed;
		z-index: 210;
		left: 50%;
		top: 50%;
		translate: -50% -50%;
		width: min(440px, calc(100vw - 32px));
		background: #fff;
		border-radius: 18px;
		padding: 24px;
		display: flex;
		flex-direction: column;
		gap: 16px;
		box-shadow: 0 40px 80px -30px #0b1b3a88;
	}
	h2 {
		font-size: 20px;
	}
	.ic {
		width: 36px;
		height: 36px;
		border-radius: 10px;
		background: var(--tint);
		color: var(--brand);
		display: grid;
		place-items: center;
	}
	textarea {
		width: 100%;
		font: inherit;
	}
</style>
