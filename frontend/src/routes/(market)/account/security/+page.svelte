<script lang="ts">
	import { enhance } from '$app/forms';
	import FormField from '$lib/ui/rfq/FormField.svelte';
	import Dialog from '$lib/ui/rfq/Dialog.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import Button from '$lib/ui/Button.svelte';
	import { ApiFail, call, describe, type FieldErrors } from '$lib/rfq/client';
	import { toasts } from '$lib/market/state.svelte';
	import { invalidateAll } from '$app/navigation';
	import ShieldCheck from 'phosphor-svelte/lib/ShieldCheck';
	import Key from 'phosphor-svelte/lib/Key';
	import Devices from 'phosphor-svelte/lib/Devices';
	import ClockCounterClockwise from 'phosphor-svelte/lib/ClockCounterClockwise';
	import SetupModal from '$lib/ui/security/SetupModal.svelte';
	import RecoveryCodes from '$lib/ui/security/RecoveryCodes.svelte';
	import { EVENT_TEXT } from '$lib/account/types';
	import { fmtDate } from '$lib/rfq/format';

	let { data } = $props();
	const mfa = $derived(data.overview.mfa);
	const codes = $derived(data.overview.recovery_codes);
	let setupOpen = $state(false);
	let offOpen = $state(false);
	let offPassword = $state('');
	let offBusy = $state(false);
	let offError = $state<string | null>(null);
	let regenOpen = $state(false);
	let fresh = $state<string[]>([]);
	let freshSaved = $state(false);
	let regenBusy = $state(false);
	let othersOpen = $state(false);
	let othersBusy = $state(false);

	$effect(() => {
		if (data.setup && !mfa.enabled) setupOpen = true;
	});

	async function turnOff() {
		if (offBusy) return;
		offBusy = true;
		offError = null;
		try {
			await call('POST', 'security/mfa/disable', { password: offPassword });
			offOpen = false;
			offPassword = '';
			toasts.push('Two-step verification is off');
			await invalidateAll();
		} catch (e) {
			offError = describe(e);
		} finally {
			offBusy = false;
		}
	}
	async function regenerate() {
		if (regenBusy) return;
		regenBusy = true;
		try {
			const r = await call<{ recovery_codes: string[] }>('POST', 'security/recovery-codes');
			fresh = r.recovery_codes;
			freshSaved = false;
		} catch (e) {
			toasts.push(describe(e));
			regenOpen = false;
		} finally {
			regenBusy = false;
		}
	}
	async function closeRegen() {
		regenOpen = false;
		fresh = [];
		await invalidateAll();
	}
	async function signOutOthers() {
		othersBusy = true;
		try {
			await call('POST', 'security/sessions/revoke-others');
			othersOpen = false;
			toasts.push('Signed out of your other devices');
			await invalidateAll();
		} catch (e) {
			toasts.push(describe(e));
		} finally {
			othersBusy = false;
		}
	}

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
	{#if data.secure}<Alert variant="warning">If you did not do this, change your password now and sign out of other devices below.</Alert>{/if}
	{#if data.recovered}<Alert variant="info">Your recovery code worked and the old authenticator was removed. Set up a new one now.</Alert>{/if}
	<section class="card ac-card">
		<div class="row g8 between"><h2><ShieldCheck size={22} weight="duotone" aria-hidden="true" /> Two-step verification</h2><span class="pill {mfa.enabled ? 'ok' : 'warn'}">{mfa.enabled ? 'On' : 'Off'}</span></div>
		<p class="muted sm">A code from your authenticator app, in addition to your password. {mfa.policy === 'required' ? 'Your role needs it.' : mfa.policy === 'recommended' ? `Your company asks for it${mfa.grace_until ? ` by ${fmtDate(mfa.grace_until)}` : ''}.` : 'We recommend it, especially before you confirm payments.'}</p>
		{#if mfa.enabled}
			<ul class="sec-list">{#each mfa.factors as f (f.id)}<li><Key size={20} weight="duotone" aria-hidden="true" /><div class="grow"><b>{f.name ?? 'Authenticator app'}</b><small>{f.added_at ? `Added ${fmtDate(f.added_at)}` : ''}{f.last_used_at ? ` · Last used ${fmtDate(f.last_used_at)}` : ''}</small></div></li>{/each}</ul>
			<div><Button variant="outline" onclick={() => { offError = null; offPassword = ''; offOpen = true; }} disabled={mfa.policy === 'required'}>Turn off</Button>{#if mfa.policy === 'required'}<small class="muted"> Your role needs it, so it stays on.</small>{/if}</div>
		{:else}
			<div><Button onclick={() => (setupOpen = true)}>Set up</Button></div>
		{/if}
	</section>
	{#if mfa.enabled}
	<section class="card ac-card">
		<h2>Recovery codes</h2>
		<p class="sm {codes.left < 3 ? 'warn-t' : 'muted'}">{codes.left} of {codes.total} left.{codes.left < 3 ? ' Create new ones soon.' : ''} Each works once if you lose your phone.</p>
		<div><Button variant="outline" onclick={() => { regenOpen = true; void regenerate(); }}>Create new codes</Button></div>
	</section>
	{/if}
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
		<h2>Active sessions</h2>
		<ul class="sec-list" aria-label="Active sessions">
			{#each data.sessions as s (s.id)}
				<li><Devices size={20} weight="duotone" aria-hidden="true" /><div class="grow"><b>{s.device}, {s.browser}</b><small>{s.network ?? 'Unknown network'}{s.last_active ? ` · ${fmtDate(s.last_active)}` : ''}</small></div>{#if s.current}<span class="pill ok">This device</span>{/if}</li>
			{:else}<li class="muted sm">No other sessions.</li>{/each}
		</ul>
		<div class="row g8 wrapf">
			<Button variant="outline" onclick={() => (othersOpen = true)} disabled={data.sessions.length < 2}>Sign out other devices</Button>
			<Button variant="outline" onclick={() => (confirm = true)}>Sign out of all devices</Button>
		</div>
	</section>
	<section class="card ac-card">
		<h2>Security activity</h2>
		<ul class="sec-list" aria-label="Recent security events">
			{#each data.events as e (e.id)}
				<li><ClockCounterClockwise size={20} weight="duotone" aria-hidden="true" /><div class="grow"><b>{EVENT_TEXT[e.type] ?? e.type}</b><small>{fmtDate(e.created_at)} · {e.device}{e.network ? ` · ${e.network}` : ''}</small></div></li>
			{:else}<li class="muted sm">Nothing yet.</li>{/each}
		</ul>
	</section>
</div>

<Dialog bind:open={confirm} title="Sign out of all devices?">
	<div class="body"><p>You will be signed out here too and need to sign in again.</p></div>
	<form method="POST" action="/account/profile?/logoutAll" use:enhance>
		<footer><Button variant="outline" onclick={() => (confirm = false)}>Cancel</Button><Button type="submit">Sign out everywhere</Button></footer>
	</form>
</Dialog>

<SetupModal bind:open={setupOpen} />

<Dialog bind:open={offOpen} title="Turn off two-step verification?" busy={offBusy}>
	<form onsubmit={(e) => { e.preventDefault(); void turnOff(); }}>
		<div class="body">
			<p>Your account will be protected by your password only. Enter your password to confirm.</p>
			{#if offError}<Alert variant="error">{offError}</Alert>{/if}
			<FormField label="Password">{#snippet children({ id })}<div class="inp"><input {id} type="password" autocomplete="current-password" bind:value={offPassword} /></div>{/snippet}</FormField>
		</div>
		<footer><Button variant="outline" onclick={() => (offOpen = false)} disabled={offBusy}>Cancel</Button><Button type="submit" loading={offBusy} disabled={!offPassword}>Turn off</Button></footer>
	</form>
</Dialog>

<Dialog bind:open={regenOpen} title="New recovery codes" busy={regenBusy || fresh.length > 0}>
	<div class="body">
		{#if fresh.length}<p>The old codes no longer work.</p><RecoveryCodes codes={fresh} bind:saved={freshSaved} />{:else}<p class="muted">Creating codes…</p>{/if}
	</div>
	<footer><Button disabled={!freshSaved} onclick={closeRegen}>Done</Button></footer>
</Dialog>

<Dialog bind:open={othersOpen} title="Sign out other devices?" busy={othersBusy}>
	<div class="body"><p>Every device except this one is signed out. Use this if you lost a phone or used a shared computer.</p></div>
	<footer><Button variant="outline" onclick={() => (othersOpen = false)} disabled={othersBusy}>Cancel</Button><Button loading={othersBusy} onclick={signOutOthers}>Sign out other devices</Button></footer>
</Dialog>

<style>
	.sec-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; }
	.sec-list li { display: flex; gap: 12px; align-items: center; padding: 10px 0; border-top: 1px solid var(--line, #e3e7f0); }
	.sec-list li:first-child { border-top: 0; }
	.sec-list small { display: block; color: var(--muted); font-size: 12.5px; }
	.pill { font-size: 12px; font-weight: 600; padding: 3px 10px; border-radius: 999px; }
	.pill.ok { background: #e6f6ec; color: #17653a; }
	.pill.warn { background: #fff4dc; color: #8a5a00; }
	.warn-t { color: #a14b00; font-weight: 600; }
	h2 { display: flex; gap: 8px; align-items: center; }
	.between { justify-content: space-between; align-items: center; }
</style>
