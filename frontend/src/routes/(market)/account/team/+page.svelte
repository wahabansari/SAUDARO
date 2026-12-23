<script lang="ts">
	import { invalidateAll } from '$app/navigation';
	import FormField from '$lib/ui/rfq/FormField.svelte';
	import Dialog from '$lib/ui/rfq/Dialog.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import Button from '$lib/ui/Button.svelte';
	import { ApiFail, call, describe, type FieldErrors } from '$lib/rfq/client';
	import { fmtDate } from '$lib/rfq/format';
	import { ROLE_TEXT, type MemberT } from '$lib/account/types';
	import { toasts } from '$lib/market/state.svelte';

	let { data } = $props();
	const me = $derived(data.me.profile.id);
	const isOwner = $derived(data.me.role === 'owner');
	const canManage = $derived(['owner', 'admin'].includes(data.me.role ?? ''));
	const owners = $derived(data.members.filter((m) => m.role === 'owner').length);

	let inviteOpen = $state(false);
	let email = $state('');
	let role = $state<'admin' | 'sales' | 'viewer'>('sales');
	let busy = $state(false);
	let errors = $state<FieldErrors>({});
	let banner = $state<string | null>(null);
	let removing = $state<MemberT | null>(null);
	let removeOpen = $state(false);
	let switching = $state(false);
	const mfaOf = (id: string) => data.security?.members.find((m) => m.user_id === id)?.mfa ?? null;
	async function flipTeamMfa() {
		if (!data.security || switching) return;
		switching = true;
		try {
			// call() opens the code prompt by itself when a fresh check is needed.
			await call('PATCH', 'company/security', { require_team_mfa: !data.security.require_team_mfa });
			toasts.push(data.security.require_team_mfa ? 'Two-step is no longer required' : 'Two-step is required. Teammates have 7 days to set it up.');
			await invalidateAll();
		} catch (e) {
			toasts.push(describe(e));
		} finally {
			switching = false;
		}
	}

	function openInvite() {
		email = '';
		role = 'sales';
		errors = {};
		banner = null;
		inviteOpen = true;
	}
	async function invite() {
		if (busy) return;
		errors = {};
		banner = null;
		if (!/^\S+@\S+\.\S+$/.test(email.trim())) return void (errors = { email: 'Enter a valid email address.' });
		busy = true;
		try {
			await call('POST', 'company/invitations', { email: email.trim(), role });
			inviteOpen = false;
			toasts.push('Invitation sent');
			await invalidateAll();
		} catch (e) {
			if (e instanceof ApiFail) errors = e.fields;
			banner = describe(e);
		} finally {
			busy = false;
		}
	}
	async function cancel(id: string) {
		try {
			await call('DELETE', `company/invitations/${id}`);
			toasts.push('Invitation cancelled');
			await invalidateAll();
		} catch (e) {
			toasts.push(describe(e));
		}
	}
	async function setRole(m: MemberT, next: string) {
		try {
			await call('PATCH', `company/members/${m.user_id}`, { role: next });
			toasts.push('Role updated');
		} catch (e) {
			toasts.push(describe(e));
		}
		await invalidateAll();
	}
	async function remove() {
		if (!removing || busy) return;
		busy = true;
		try {
			await call('DELETE', `company/members/${removing.user_id}`);
			removeOpen = false;
			toasts.push('Member removed');
			await invalidateAll();
		} catch (e) {
			banner = describe(e);
		} finally {
			busy = false;
		}
	}
	const why = (m: MemberT): string | null =>
		m.role === 'owner' && owners < 2 ? 'The last owner cannot be changed or removed.' : m.role === 'owner' && !isOwner ? 'Only an owner can change an owner.' : null;
</script>

<section class="card ac-card">
	<div class="row g8" style="justify-content:space-between"><h2>Team</h2>{#if canManage}<Button onclick={openInvite}>Invite teammate</Button>{/if}</div>
	{#if !canManage}<Alert variant="info">Only owners and admins can invite or remove people.</Alert>{/if}
	{#if isOwner && data.security}
		<div class="ac-sw">
			<div class="grow"><b>Require two-step for team</b><small>Everyone in the company must use an authenticator app. New rules start with a 7-day grace period.</small></div>
			<button type="button" role="switch" aria-checked={data.security.require_team_mfa} aria-label="Require two-step for team" class="btn sm {data.security.require_team_mfa ? 'btn-p' : 'btn-o'}" disabled={switching} onclick={flipTeamMfa}>{data.security.require_team_mfa ? 'On' : 'Off'}</button>
		</div>
	{/if}
	<div style="overflow-x:auto">
		<table class="ac-tbl">
			<thead><tr><th>Person</th><th>Role</th><th>Joined</th>{#if data.security}<th>Two-step</th>{/if}<th></th></tr></thead>
			<tbody>
				{#each data.members as m (m.user_id)}
					<tr>
						<td><b>{m.full_name}</b>{#if m.user_id === me} <span class="chip">You</span>{/if}<div class="muted sm">{m.email ?? ''}</div></td>
						<td>
							{#if isOwner && !why(m) && m.user_id !== me}
								<div class="inp sel sm"><select aria-label="Role for {m.full_name}" value={m.role} onchange={(e) => void setRole(m, e.currentTarget.value)}>{#each ['owner', 'admin', 'sales', 'viewer'] as r (r)}<option>{r}</option>{/each}</select></div>
							{:else}<span title={why(m) ?? ROLE_TEXT[m.role]}>{m.role}</span>{/if}
						</td>
						<td>{fmtDate(m.joined_at)}</td>
						{#if data.security}<td>{#if mfaOf(m.user_id)}<span class="chip">{mfaOf(m.user_id) === 'on' ? 'On' : mfaOf(m.user_id) === 'grace' ? 'Grace period' : 'Off'}</span>{/if}</td>{/if}
						<td style="text-align:right">
							{#if canManage && m.user_id !== me}<button type="button" class="btn btn-t sm" disabled={Boolean(why(m))} title={why(m) ?? undefined} onclick={() => { removing = m; banner = null; removeOpen = true; }}>Remove</button>{/if}
						</td>
					</tr>
				{/each}
			</tbody>
		</table>
	</div>
</section>

{#if canManage}
	<section class="card ac-card" style="margin-top:20px">
		<h2>Pending invitations</h2>
		{#if !data.invitations.length}<p class="muted sm">No open invitations.</p>{:else}
			<ul class="plain">
				{#each data.invitations as i (i.id)}
					<li class="row g8" style="justify-content:space-between"><span><b>{i.email}</b> <span class="chip">{i.role}</span> <small class="muted">expires {fmtDate(i.expires_at)}</small></span><button type="button" class="btn btn-t sm" onclick={() => void cancel(i.id)}>Cancel</button></li>
				{/each}
			</ul>
		{/if}
	</section>
{/if}

<Dialog bind:open={inviteOpen} title="Invite a teammate" {busy}>
	<form class="contents" onsubmit={(e) => { e.preventDefault(); void invite(); }} novalidate>
		<div class="body">
			{#if banner}<Alert variant="error">{banner}</Alert>{/if}
			<FormField label="Work email" error={errors.email}>{#snippet children({ id, invalid })}<div class="inp" class:bad={invalid}><input {id} type="email" bind:value={email} autocomplete="off" /></div>{/snippet}</FormField>
			<FormField label="Role" hint={ROLE_TEXT[role]}>{#snippet children({ id })}<div class="inp sel"><select {id} bind:value={role}><option value="admin">Admin</option><option value="sales">Sales</option><option value="viewer">Viewer</option></select></div>{/snippet}</FormField>
		</div>
		<footer><Button variant="outline" onclick={() => (inviteOpen = false)} disabled={busy}>Cancel</Button><Button type="submit" loading={busy}>Send invitation</Button></footer>
	</form>
</Dialog>

<Dialog bind:open={removeOpen} title="Remove this person?" {busy}>
	<div class="body">
		{#if banner}<Alert variant="error">{banner}</Alert>{/if}
		<p>{removing?.full_name} will lose access to {data.me.company?.legal_name} straight away.</p>
	</div>
	<footer><Button variant="outline" onclick={() => (removeOpen = false)} disabled={busy}>Cancel</Button><Button onclick={remove} loading={busy}>Remove</Button></footer>
</Dialog>
