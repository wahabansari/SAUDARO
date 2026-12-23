<script lang="ts">
	import { invalidateAll } from '$app/navigation';
	import Alert from '$lib/ui/Alert.svelte';
	import Button from '$lib/ui/Button.svelte';
	import { ApiFail, call, describe, upload } from '$lib/rfq/client';
	import { fmtDate } from '$lib/rfq/format';
	import { LEVEL_TEXT, PAPER_LABEL } from '$lib/sell/types';
	import { toasts } from '$lib/market/state.svelte';

	let { data } = $props();
	const v = $derived(data.v);
	const app = $derived(v?.application ?? null);
	const open = $derived(app && ['draft', 'needs_changes', 'submitted', 'in_review'].includes(app.status));
	const editable = $derived(app && ['draft', 'needs_changes'].includes(app.status));
	const canAct = $derived(['owner', 'admin'].includes(data.role ?? ''));
	let busy = $state(false);
	let banner = $state<string | null>(null);

	async function run(fn: () => Promise<unknown>, ok: string) {
		if (busy) return;
		busy = true;
		banner = null;
		try {
			await fn();
			toasts.push(ok);
			await invalidateAll();
		} catch (e) {
			banner = e instanceof ApiFail && Array.isArray(e.extra.missing) ? `${describe(e)} Missing: ${(e.extra.missing as string[]).map((k) => PAPER_LABEL[k] ?? k).join(', ')}.` : describe(e);
		} finally {
			busy = false;
		}
	}
	const start = (level: 2 | 3) => run(() => call('POST', 'store/verification/applications', { target_level: level }), 'Application started');
	const submit = () => run(() => call('POST', `store/verification/applications/${app!.id}/submit`), 'Submitted for review');
	const withdraw = () => run(() => call('POST', `store/verification/applications/${app!.id}/withdraw`), 'Application withdrawn');
	const drop = (id: string) => run(() => call('DELETE', `store/verification/applications/${app!.id}/documents/${id}`), 'Paper removed');
	function add(kind: string, e: Event & { currentTarget: HTMLInputElement }) {
		const f = e.currentTarget.files?.[0];
		e.currentTarget.value = '';
		if (f) void run(() => upload(`store/verification/applications/${app!.id}/documents`, f, { kind }), 'Paper uploaded');
	}
	const tone = (s: string) => (s === 'accepted' || s === 'approved' ? 'ok' : s === 'rejected' ? 'bad' : '');
</script>

<div class="col" style="gap:20px;max-width:760px">
	<section class="card ac-card">
		<h2>Your level</h2>
		<p><b>{LEVEL_TEXT[v?.level ?? 1]}</b>{#if v?.verified_until} <span class="muted sm">· valid until {fmtDate(v.verified_until)}</span>{/if}</p>
		<p class="muted sm">Higher levels earn a badge on your store and products, and rank higher in search.</p>
		{#if banner}<Alert variant="error">{banner}</Alert>{/if}
		{#if !open && canAct}
			<div class="row g8" style="flex-wrap:wrap">
				{#if (v?.level ?? 1) < 2}<Button onclick={() => start(2)} loading={busy}>Apply for Level 2</Button>{/if}
				{#if (v?.level ?? 1) < 3}<Button variant="outline" onclick={() => start(3)} loading={busy}>Apply for Level 3</Button>{/if}
			</div>
		{/if}
		{#if app && !open}<p class="muted sm">Last application: <span class="chip {tone(app.status)}">{app.status.replace('_', ' ')}</span>{#if app.decision_note} {app.decision_note}{/if}</p>{/if}
	</section>

	{#if app && open}
		<section class="card ac-card">
			<div class="row g8" style="justify-content:space-between"><h2>Application for Level {app.target_level}</h2><span class="chip">{app.status.replace('_', ' ')}</span></div>
			{#if app.status === 'needs_changes' && app.decision_note}<Alert variant="warning">{app.decision_note}</Alert>{/if}
			{#if app.status === 'submitted' || app.status === 'in_review'}<Alert variant="info">Our team is checking your papers. We usually answer within 2 working days.</Alert>{/if}
			<ul class="ac-check">
				{#each app.required as kind (kind)}
					{@const paper = app.papers.find((p) => p.kind === kind)}
					<li class:done={Boolean(paper)}>
						<span class="tick">{#if paper}✓{/if}</span>
						<span class="grow"><b>{PAPER_LABEL[kind] ?? kind}</b>{#if paper}<small class="muted"> · {paper.original_name ?? 'uploaded'} · <span class="chip {tone(paper.status)}">{paper.status}</span>{#if paper.reject_note} {paper.reject_note}{/if}</small>{/if}</span>
						{#if editable && canAct}
							{#if paper}<button type="button" class="btn btn-t sm" onclick={() => void drop(paper.id)} disabled={busy}>Remove</button>{/if}
							<label class="btn btn-o sm">{paper ? 'Replace' : 'Upload'}<input type="file" hidden accept="application/pdf,image/png,image/jpeg" onchange={(e) => add(kind, e)} disabled={busy} /></label>
						{/if}
					</li>
				{/each}
			</ul>
			{#if canAct}
				<div class="row g8" style="justify-content:flex-end;flex-wrap:wrap">
					<Button variant="outline" onclick={withdraw} loading={busy}>Withdraw</Button>
					{#if editable}<Button onclick={submit} loading={busy} disabled={app.missing.length > 0}>Submit for review</Button>{/if}
				</div>
			{/if}
		</section>
	{/if}
</div>
