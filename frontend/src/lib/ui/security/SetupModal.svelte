<script lang="ts">
	import { invalidateAll } from '$app/navigation';
	import Copy from 'phosphor-svelte/lib/Copy';
	import Dialog from '$lib/ui/rfq/Dialog.svelte';
	import Button from '$lib/ui/Button.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import CodeInput from './CodeInput.svelte';
	import RecoveryCodes from './RecoveryCodes.svelte';
	import { call, describe } from '$lib/rfq/client';
	import { toasts } from '$lib/market/state.svelte';

	let { open = $bindable(), onDone }: { open: boolean; onDone?: () => void } = $props();

	let step = $state<1 | 2 | 3>(1);
	let qr = $state('');
	let secret = $state('');
	let factorId = $state('');
	let code = $state('');
	let codes = $state<string[]>([]);
	let saved = $state(false);
	let busy = $state(false);
	let error = $state<string | null>(null);
	let started = $state(false);

	$effect(() => {
		if (open && !started) void begin();
		if (!open) started = false;
	});

	async function begin() {
		started = true;
		step = 1;
		code = '';
		error = null;
		saved = false;
		codes = [];
		busy = true;
		try {
			const r = await call<{ factor_id: string; secret: string; qr: string }>('POST', 'security/mfa/enroll');
			factorId = r.factor_id;
			secret = r.secret;
			qr = r.qr;
		} catch (e) {
			error = describe(e);
		} finally {
			busy = false;
		}
	}

	async function confirm(value = code) {
		if (busy || value.length !== 6) return;
		busy = true;
		error = null;
		try {
			const r = await call<{ recovery_codes: string[] }>('POST', 'security/mfa/verify-enrollment', { factor_id: factorId, code: value });
			codes = r.recovery_codes;
			secret = '';
			qr = '';
			step = 3;
		} catch (e) {
			error = describe(e);
			code = '';
		} finally {
			busy = false;
		}
	}

	async function done() {
		open = false;
		codes = [];
		toasts.push('Two-step verification is on');
		await invalidateAll();
		onDone?.();
	}

	async function copySecret() {
		try {
			await navigator.clipboard.writeText(secret);
			toasts.push('Key copied');
		} catch {
			toasts.push('Could not copy. Select the key and copy it by hand.');
		}
	}
</script>

<!-- Step 3 cannot be closed by accident: closing before saving would lose the only copy of the codes. -->
<Dialog bind:open title={step === 1 ? 'Set up two-step verification' : step === 2 ? 'Enter the code' : 'Save your recovery codes'} busy={busy || step === 3} wide>
	{#if step === 1}
		<div class="body">
			<ol class="steps" aria-label="Progress"><li class="on">1 Scan</li><li>2 Confirm</li><li>3 Save codes</li></ol>
			{#if error}<Alert variant="error">{error}</Alert>{/if}
			{#if !qr && !error}
				<div class="sk" aria-busy="true" aria-label="Preparing your code">
					<i class="sk-l w80"></i><i class="sk-l w60"></i>
					<div class="scan"><i class="sk-box"></i><div class="manual"><i class="sk-l w40"></i><i class="sk-l w100 tall"></i></div></div>
				</div>
			{:else}
				<p>Open Google Authenticator, Microsoft Authenticator or Authy and scan this code.</p>
				<div class="scan">
					{#if qr}<img src={qr} alt="QR code for your authenticator app" width="180" height="180" />{/if}
					<div class="manual">
						<small>Cannot scan? Type this key into the app.</small>
						<div class="key"><code>{secret || '…'}</code><button type="button" class="ibtn" aria-label="Copy key" disabled={!secret} onclick={copySecret}><Copy size={16} aria-hidden="true" weight="duotone" /></button></div>
					</div>
				</div>
			{/if}
		</div>
		<footer><Button variant="outline" onclick={() => (open = false)}>Cancel</Button><Button disabled={!qr} onclick={() => (step = 2)}>Next</Button></footer>
	{:else if step === 2}
		<form onsubmit={(e) => { e.preventDefault(); void confirm(); }}>
			<div class="body">
				<ol class="steps" aria-label="Progress"><li>1 Scan</li><li class="on">2 Confirm</li><li>3 Save codes</li></ol>
				<p>Enter the 6-digit code your app shows now. Two-step verification turns on only after a correct code.</p>
				<CodeInput bind:value={code} {error} disabled={busy} onComplete={(c) => void confirm(c)} />
			</div>
			<footer><Button variant="outline" onclick={() => (step = 1)} disabled={busy}>Back</Button><Button type="submit" loading={busy} disabled={code.length !== 6}>Turn on</Button></footer>
		</form>
	{:else}
		<div class="body">
			<ol class="steps" aria-label="Progress"><li>1 Scan</li><li>2 Confirm</li><li class="on">3 Save codes</li></ol>
			<RecoveryCodes {codes} bind:saved />
		</div>
		<footer><Button disabled={!saved} onclick={done}>Done</Button></footer>
	{/if}
</Dialog>

<style>
	.steps { display: flex; gap: 6px; list-style: none; margin: 0; padding: 0; font-size: 12.5px; color: var(--muted, #5b6b88); flex-wrap: wrap; }
	.steps li { padding: 4px 10px; border-radius: 999px; background: var(--s2, #f4f6fb); }
	.steps li.on { background: var(--tint-l, #e8efff); color: var(--navy2, #13306b); font-weight: 600; }
	.scan { display: flex; gap: 20px; align-items: center; flex-wrap: wrap; }
	.scan img { width: 180px; height: 180px; border: 1px solid var(--line, #e3e7f0); border-radius: 12px; background: #fff; }
	.sk { display: flex; flex-direction: column; gap: 12px; }
	.sk-l, .sk-box { display: block; border-radius: 8px; background: linear-gradient(90deg, var(--s2, #f4f6fb) 25%, #fff 50%, var(--s2, #f4f6fb) 75%); background-size: 200% 100%; animation: shim 1.2s linear infinite; }
	.sk-l { height: 14px; } .sk-l.tall { height: 40px; } .w100 { width: 100%; } .w80 { width: 80%; } .w60 { width: 60%; } .w40 { width: 40%; }
	.sk-box { width: 180px; height: 180px; border-radius: 12px; }
	@keyframes shim { to { background-position: -200% 0; } }
	.manual { display: flex; flex-direction: column; gap: 6px; min-width: 0; flex: 1; }
	.key { display: flex; gap: 8px; align-items: center; background: var(--s2, #f4f6fb); border: 1px solid var(--line, #e3e7f0); border-radius: 10px; padding: 8px 10px; }
	.key code { font: 600 13px ui-monospace, monospace; word-break: break-all; flex: 1; letter-spacing: 0.06em; }
	@media (prefers-reduced-motion: reduce) { .sk-l, .sk-box { animation: none; } }
</style>
