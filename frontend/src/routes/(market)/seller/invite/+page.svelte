<script lang="ts">
	import Meta from '$lib/ui/market/Meta.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import Chip from '$lib/ui/m5/Chip.svelte';
	import CopyField from '$lib/ui/m5/CopyField.svelte';
	import Field from '$lib/ui/rfq/FormField.svelte';
	import Dialog from '$lib/ui/rfq/Dialog.svelte';
	import ConfirmDialog from '$lib/ui/orders/ConfirmDialog.svelte';
	import { Act } from '$lib/orders/act.svelte';
	import { upload, ApiFail } from '$lib/rfq/client';
	import { invalidateAll } from '$app/navigation';
	import { toasts } from '$lib/market/state.svelte';
	import { INVITE_STATUS, CLAIM_STATUS, REWARDS, parseEmails, plainDate } from '$lib/m5/format';

	let { data } = $props();
	const r = $derived(data.ref);
	const top = $derived(r.milestones.at(-1)?.at ?? 1);
	const share = $derived(`https://wa.me/?text=${encodeURIComponent(data.shareText || r.link)}`);

	// invitations
	const inviteAct = new Act();
	let raw = $state('');
	const parsed = $derived(parseEmails(raw));
	async function invite() {
		if (!parsed.good.length || parsed.bad.length) return;
		const out = await inviteAct.run<{ queued: number; skipped: unknown[] }>('POST', 'referral/invitations', { emails: parsed.good.slice(0, 10) });
		if (out) { toasts.push(`${out.queued} invitations sent${out.skipped?.length ? `, ${out.skipped.length} skipped` : ''}`); raw = ''; }
	}
	const rowAct = new Act();
	let delId = $state<string | null>(null);
	let dDel = $state(false);
	async function resend(id: string) { await rowAct.run('POST', `referral/invitations/${id}/resend`, undefined, 'Reminder sent'); }
	async function drop() { if (delId && (await rowAct.run('DELETE', `referral/invitations/${delId}`, undefined, 'Invitation cancelled'))) dDel = false; }

	// history claims
	let dClaim = $state(false);
	const claimAct = new Act();
	let c = $state({ counterparty_name: '', counterparty_country: '', counterparty_email: '', goods_summary: '', year: String(new Date().getFullYear()) });
	let proof = $state<File | null>(null);
	let claimProblem = $state<string | null>(null);
	async function submitClaim() {
		claimProblem = null;
		const made = await claimAct.run<{ id: string }>('POST', 'history-claims', {
			counterparty_name: c.counterparty_name.trim(), counterparty_country: c.counterparty_country.trim().toUpperCase(),
			counterparty_email: c.counterparty_email.trim() || null, goods_summary: c.goods_summary.trim(), year: Number(c.year)
		});
		if (!made) return;
		if (proof) {
			try { await upload(`history-claims/${made.id}/files?kind=invoice`, proof); } catch (e) { claimProblem = e instanceof ApiFail ? e.message : 'The file could not be added. You can add it later.'; }
		}
		dClaim = false;
		c = { ...c, counterparty_name: '', counterparty_email: '', goods_summary: '' };
		proof = null;
		await invalidateAll();
	}
</script>

<Meta title="Invite and earn" description="Invite companies to Saudaro and earn plan rewards." noindex />
<div class="rq-page od-page"><div class="wrap">
	<div class="ph">
	<nav class="crumb" aria-label="Breadcrumb"><a href="/">Home</a><span aria-hidden="true">›</span><a href="/sell">Seller area</a><span aria-hidden="true">›</span><b>Invite</b></nav>
	<div class="od-head"><div><h1>Invite and earn</h1><p>A company counts once it is verified. We count it only after our check, so self-referrals do not count.</p></div></div>
	</div>

	<div class="sh-grid">
		<section class="card od-card"><h2>Your invite link</h2>
			<CopyField label="Invite link" value={r.link} />
			<div class="row g8"><a class="btn btn-o btn-sm" href={share} target="_blank" rel="noopener noreferrer">WhatsApp</a></div>
			<p class="od-note">Your code: <b class="od-mono">{r.code}</b></p>
		</section>
		<section class="card od-card"><h2>Rewards</h2>
			<p><b>{r.counted}</b> counted{#if r.next_milestone} · next reward at <b>{r.next_milestone}</b>{/if}</p>
			<div class="rw-bar" role="img" aria-label="{r.counted} of {top} counted"><i style="width:{Math.min(100, (r.counted / top) * 100)}%"></i></div>
			<div class="rw-ladder">
				{#each r.milestones as m (m.at)}
					<div class="rw-step" class:on={m.reached}><span class="c">{m.at}</span><span><b>{m.rewards.map((x) => REWARDS[x] ?? x).join(' + ')}</b><br /><small class="od-note">{m.reached ? 'Earned' : `${Math.max(0, m.at - r.counted)} more to go`}</small></span></div>
				{/each}
			</div>
		</section>
		<section class="card od-card" style="grid-column:1/-1"><h2>Invite by email</h2>
			{#if inviteAct.error}<div role="alert"><Alert variant="error">{inviteAct.error}</Alert></div>{/if}
			<Field label="Email addresses" hint="Up to 10, separated by commas or spaces." error={inviteAct.fields.emails}>{#snippet children({ id })}<div class="inp ta"><textarea {id} bind:value={raw} rows="2" placeholder="name@company.com, other@company.com"></textarea></div>{/snippet}</Field>
			{#if parsed.good.length || parsed.bad.length}<div class="chips-in">{#each parsed.good as g (g)}<span>{g}</span>{/each}{#each parsed.bad as b (b)}<span class="bad">{b} (not valid)</span>{/each}</div>{/if}
			<div><button class="btn btn-p" type="button" disabled={inviteAct.busy || !parsed.good.length || parsed.bad.length > 0 || parsed.good.length > 10} onclick={invite}>{inviteAct.busy ? 'Sending…' : 'Send invitations'}</button></div>
			{#if data.invitations.length}
				<ul class="iv-rows">{#each data.invitations as i (i.id)}
					<li class="iv-row" style="grid-template-columns:1.5fr 1fr auto auto">
						<span dir="auto">{i.email ?? 'Link'}</span><Chip status={i.status} table={INVITE_STATUS} /><span class="od-note">{plainDate(i.sent_at ?? i.created_at)}</span>
						<span class="row g8">{#if i.status === 'invited'}<button class="btn btn-o btn-sm" type="button" onclick={() => resend(i.id)} disabled={rowAct.busy}>Remind</button><button class="btn btn-t btn-sm" type="button" onclick={() => { delId = i.id; rowAct.reset(); dDel = true; }}>Cancel</button>{/if}</span>
					</li>{/each}</ul>
			{/if}
			{#if rowAct.error && !dDel}<p class="err" role="alert">{rowAct.error}</p>{/if}
		</section>
		<section class="card od-card" style="grid-column:1/-1"><h2>Your past deals</h2>
			<p>Did you trade with a company before Saudaro? Tell us. After we check it, it can count towards your trade history on your store.</p>
			<div><button class="btn btn-o" type="button" onclick={() => { claimAct.reset(); dClaim = true; }}>Add a past deal</button></div>
			{#if data.claims.length}<ul class="iv-rows">{#each data.claims as cl (cl.id)}
				<li class="iv-row" style="grid-template-columns:1.5fr 1fr auto"><span><b dir="auto">{cl.counterparty_name}</b><small>{cl.counterparty_country} · {cl.year}</small></span><span dir="auto" class="od-note">{cl.goods_summary}</span><Chip status={cl.status} table={CLAIM_STATUS} /></li>{/each}</ul>{/if}
		</section>
	</div>
</div></div>

<ConfirmDialog bind:open={dDel} title="Cancel invitation" text="The link in that email stops counting for this invitation." confirm="Cancel invitation" danger busy={rowAct.busy} error={rowAct.error} requestId={rowAct.requestId} onconfirm={drop} />

<Dialog bind:open={dClaim} title="Add a past deal" busy={claimAct.busy}>
	<form onsubmit={(e) => { e.preventDefault(); void submitClaim(); }}>
		<div class="body">
			{#if claimAct.error}<div role="alert"><Alert variant="error">{claimAct.error}</Alert></div>{/if}
			{#if claimProblem}<Alert variant="warning">{claimProblem}</Alert>{/if}
			<Field label="Company you traded with" error={claimAct.fields.counterparty_name}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={c.counterparty_name} maxlength="200" dir="auto" /></div>{/snippet}</Field>
			<div class="iv-grid2">
				<Field label="Country code" hint="Two letters, like AE" error={claimAct.fields.counterparty_country}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={c.counterparty_country} maxlength="2" autocapitalize="characters" /></div>{/snippet}</Field>
				<Field label="Year" error={claimAct.fields.year}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={c.year} inputmode="numeric" maxlength="4" /></div>{/snippet}</Field>
			</div>
			<Field label="Their email" optional hint="We may ask them to confirm." error={claimAct.fields.counterparty_email}>{#snippet children({ id })}<div class="inp"><input {id} type="email" bind:value={c.counterparty_email} /></div>{/snippet}</Field>
			<Field label="What you traded" count={[c.goods_summary.length, 300]} error={claimAct.fields.goods_summary}>{#snippet children({ id })}<div class="inp ta"><textarea {id} bind:value={c.goods_summary} maxlength="300" rows="2" dir="auto"></textarea></div>{/snippet}</Field>
			<Field label="An invoice or contract" optional hint="PDF or picture, up to 10 MB.">{#snippet children({ id })}<div class="inp"><input {id} type="file" accept=".pdf,.jpg,.jpeg,.png" onchange={(e) => (proof = e.currentTarget.files?.[0] ?? null)} /></div>{/snippet}</Field>
		</div>
		<footer><button type="button" class="btn btn-o" onclick={() => (dClaim = false)} disabled={claimAct.busy}>Cancel</button><button type="submit" class="btn btn-p" disabled={claimAct.busy}>{claimAct.busy ? 'Sending…' : 'Send'}</button></footer>
	</form>
</Dialog>
