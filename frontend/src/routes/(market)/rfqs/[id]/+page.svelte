<script lang="ts">
	import { invalidateAll, goto } from '$app/navigation';
	import { page } from '$app/state';
	import { onMount } from 'svelte';
	import Switch from '$lib/ui/Switch.svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import Button from '$lib/ui/Button.svelte';
	import Dialog from '$lib/ui/rfq/Dialog.svelte';
	import FormField from '$lib/ui/rfq/FormField.svelte';
	import StatusChip from '$lib/ui/rfq/StatusChip.svelte';
	import Countdown from '$lib/ui/rfq/Countdown.svelte';
	import QuotesPanel from '$lib/ui/rfq/QuotesPanel.svelte';
	import ComparePanel from '$lib/ui/rfq/ComparePanel.svelte';
	import { toasts } from '$lib/market/state.svelte';
	import { ApiFail, call, describe, type FieldErrors } from '$lib/rfq/client';
	import { EVENT_TEXT, countryOf, fmtDate, fmtDateTime, fmtMoney, fmtQty } from '$lib/rfq/format';
	import type { Question, Rfq } from '$lib/rfq/types';
	import FileText from 'phosphor-svelte/lib/FileText';
	import PencilSimple from 'phosphor-svelte/lib/PencilSimple';

	let { data } = $props();
	const r = $derived(data.rfq);
	const open = $derived(r.status === 'open');
	const canAct = $derived(['owner', 'admin', 'sales'].includes(data.role));
	const highlight = $derived(page.url.searchParams.get('quote'));
	type Tab = 'quotes' | 'compare' | 'qa' | 'activity';
	let tab = $state<Tab>((['quotes', 'compare', 'qa', 'activity'] as string[]).includes(page.url.searchParams.get('tab') ?? '') ? (page.url.searchParams.get('tab') as Tab) : 'quotes');
	let selected = $state<string[]>([]);
	// Quotes that arrived after the page was shown. They wait behind a banner so rows do not jump.
	let waiting = $state(0);
	let serverNow = $state(0);
	$effect(() => {
		serverNow = data.serverNow;
	});
	const offset = $derived(data.serverNow - Date.now());
	const reason = $derived(r.status === 'closed' ? 'Closed by you.' : r.status === 'expired' ? 'The deadline passed.' : r.status === 'awarded' ? 'Awarded.' : r.status === 'cancelled' ? 'Cancelled by you.' : null);

	onMount(() => {
		const t = setInterval(async () => {
			if (document.visibilityState !== 'visible' || !open) return;
			try {
				const fresh = await call<Rfq>('GET', `rfqs/${r.id}`);
				waiting = Math.max(0, fresh.quote_count - data.quotes.length);
				if (fresh.status !== r.status) await invalidateAll();
			} catch {
				/* the next poll tries again */
			}
		}, 20_000);
		return () => clearInterval(t);
	});
	async function showNew() {
		waiting = 0;
		await invalidateAll();
	}

	// ---- actions
	type Dlg = 'extend' | 'close' | 'cancel' | 'link' | 'answer' | null;
	let dlg = $state<Dlg>(null);
	let dlgOpen = $state(false);
	let busy = $state(false);
	let err = $state<string | null>(null);
	let fieldErr = $state<FieldErrors>({});
	let extendTo = $state('');
	let linkOnce = $state<string | null>(null);
	const show = (d: Dlg) => ((dlg = d), (err = null), (fieldErr = {}), (dlgOpen = true));
	$effect(() => {
		if (!dlgOpen) linkOnce = dlg === 'link' ? null : linkOnce;
	});

	async function run(path: string, body?: unknown, done?: string) {
		if (busy) return false;
		busy = true;
		err = null;
		fieldErr = {};
		try {
			await call<Rfq>('POST', `rfqs/${r.id}/${path}`, body);
			if (done) toasts.push(done);
			await invalidateAll();
			return true;
		} catch (e) {
			if (e instanceof ApiFail) fieldErr = e.fields;
			err = describe(e);
			if (e instanceof ApiFail && e.code === 'RFQ_NOT_OPEN') await invalidateAll();
			return false;
		} finally {
			busy = false;
		}
	}
	async function extend() {
		if (!extendTo) return void (fieldErr = { quotes_due_at: 'Choose a new deadline.' });
		if (await run('extend', { quotes_due_at: new Date(extendTo).toISOString() }, 'Deadline extended')) dlgOpen = false;
	}
	async function closeRfq() {
		if (await run('close', undefined, 'RFQ closed')) dlgOpen = false;
	}
	async function cancelRfq() {
		if (await run('cancel', undefined, 'RFQ cancelled')) dlgOpen = false;
	}
	async function rotate() {
		busy = true;
		err = null;
		try {
			const next = await call<Rfq>('POST', `rfqs/${r.id}/rotate-link`);
			linkOnce = next.private_link ? `${location.origin}/rfq/join/${next.private_link}` : null;
		} catch (e) {
			err = describe(e);
		} finally {
			busy = false;
		}
	}
	async function copy(text: string) {
		try {
			await navigator.clipboard.writeText(text);
			toasts.push('Link copied');
		} catch {
			toasts.push('Copy failed. Select the link and copy it.');
		}
	}
	async function openFile(id: string) {
		try {
			const res = await call<{ url: string }>('GET', `rfqs/${r.id}/attachments/${id}/link`);
			window.open(res.url, '_blank', 'noopener,noreferrer');
		} catch (e) {
			toasts.push(describe(e));
		}
	}

	// ---- Q&A
	let answerFor = $state<Question | null>(null);
	let answerText = $state('');
	let answerPublic = $state(true);
	const startAnswer = (q: Question) => ((answerFor = q), (answerText = ''), (answerPublic = true), show('answer'));
	async function sendAnswer() {
		if (!answerFor || busy) return;
		if (!answerText.trim()) return void (fieldErr = { answer: 'Write an answer.' });
		busy = true;
		err = null;
		try {
			await call('POST', `rfqs/${r.id}/questions/${answerFor.id}/answer`, { answer: answerText.trim(), is_public: answerPublic });
			dlgOpen = false;
			toasts.push('Answer sent');
			await invalidateAll();
		} catch (e) {
			if (e instanceof ApiFail) fieldErr = e.fields;
			err = describe(e);
		} finally {
			busy = false;
		}
	}
	const maxDue = $derived(r.published_at ? new Date(new Date(r.published_at).getTime() + 60 * 86_400_000).toISOString().slice(0, 16) : '');
	function setTab(t: Tab) {
		tab = t;
		const p = new URLSearchParams(page.url.searchParams);
		t === 'quotes' ? p.delete('tab') : p.set('tab', t);
		void goto(`?${p}`, { replaceState: true, keepFocus: true, noScroll: true });
	}
	const unanswered = $derived(data.questions.filter((q) => !q.answer).length);
</script>

<Meta title={r.number ? `RFQ ${r.number}` : 'RFQ'} description="Your request for quotation." noindex />

<div class="rq-page"><div class="wrap">
	<div class="ph">
	<nav class="crumb" aria-label="Breadcrumb"><a href="/">Home</a><span aria-hidden="true">›</span><a href="/rfqs">My RFQs</a><span aria-hidden="true">›</span><b>{r.number ?? 'Draft'}</b></nav>

	<div class="rq-head">
		<div>
			<div class="row g8"><StatusChip status={r.status} /><span class="muted sm mono">{r.number}</span>{#if open}<Countdown until={r.quotes_due_at} {offset} />{/if}</div>
			<h1 style="margin-top:8px">{r.product_name}</h1>
			<p>{fmtQty(r.quantity, r.unit)} · to {countryOf(r.dest_country)}{r.dest_port ? `, ${r.dest_port}` : ''} · {r.incoterm}</p>
		</div>
		{#if open}
			<div class="row g8" style="flex-wrap:wrap">
				<a class="btn btn-o" href="/rfqs/{r.id}/edit" aria-disabled={!canAct} class:disabled={!canAct}><PencilSimple size={16} aria-hidden="true" weight="duotone" /> Edit RFQ</a>
				<button type="button" class="btn btn-o" disabled={!canAct} title={canAct ? undefined : 'Your role cannot do this'} onclick={() => { extendTo = ''; show('extend'); }}>Extend deadline</button>
				{#if r.visibility === 'private_link'}<button type="button" class="btn btn-o" disabled={!canAct} onclick={() => show('link')}>New private link</button>{/if}
				{#if r.quote_count === 0}<button type="button" class="btn btn-o" disabled={!canAct} onclick={() => show('cancel')}>Cancel RFQ</button>{/if}
				<button type="button" class="btn btn-p" disabled={!canAct} onclick={() => show('close')}>Close RFQ</button>
			</div>
		{:else if r.status === 'expired' || r.status === 'closed'}
			<a class="btn btn-o" href="/rfqs/new">Post a similar RFQ</a>
		{/if}
	</div>
	</div>

	{#if reason}<div class="rq-banner info" style="margin-bottom:16px">{reason} Quotations stay readable, but nothing can change.</div>{/if}

	<div class="tabs rq-tabs" role="tablist" aria-label="RFQ sections">
		{#each [['quotes', `Quotes (${data.quotes.length})`], ['compare', `Compare${selected.length ? ` (${selected.length})` : ''}`], ['qa', `Q&A${unanswered ? ` (${unanswered} new)` : ''}`], ['activity', 'Activity']] as [id, label] (id)}
			<a href="?tab={id}" class:on={tab === id} role="tab" aria-selected={tab === id} onclick={(e) => { e.preventDefault(); setTab(id as Tab); }}>{label}</a>
		{/each}
	</div>

	<div class="rq-detail" style="margin-top:20px">
		<div>
			{#if waiting > 0 && tab === 'quotes'}
				<div class="rq-new" role="status"><span>{waiting} new {waiting === 1 ? 'quote' : 'quotes'}</span><button type="button" class="btn btn-p btn-sm" onclick={showNew}>Show</button></div>
			{/if}
			{#if tab === 'quotes'}
				<QuotesPanel quotes={data.quotes} sort={data.sort} verified={data.verified} bind:selected {canAct} rfqOpen={open} rfqQty={r.quantity} {highlight} />
			{:else if tab === 'compare'}
				<ComparePanel rfqId={r.id} ids={selected} />
			{:else if tab === 'qa'}
				{#if data.questions.length === 0}
					<div class="card rq-empty"><h2>No questions yet</h2><p>Stores can ask about your request. Public answers help every store that quotes.</p></div>
				{:else}
					<div class="col g12">
						{#each data.questions as q (q.id)}
							<div class="card pad">
								<div class="row" style="justify-content:space-between;align-items:flex-start"><div><b>{q.question}</b><div class="muted xs">{q.store_name ?? 'A store'} · {fmtDateTime(q.created_at)}</div></div>{#if q.is_public}<span class="tag b">Public answer</span>{/if}</div>
								{#if q.answer}<p style="margin-top:8px;white-space:pre-wrap">{q.answer}</p>
								{:else if open && canAct}<div style="margin-top:10px"><button type="button" class="btn btn-o btn-sm" onclick={() => startAnswer(q)}>Answer</button></div>{:else}<p class="muted" style="margin-top:8px">Not answered yet.</p>{/if}
							</div>
						{/each}
					</div>
				{/if}
			{:else}
				{#if r.events.length === 0}
					<div class="card rq-empty"><h2>No activity yet</h2></div>
				{:else}
					<section class="card rq-act"><h3>Activity</h3>
						<ol class="rq-tl">
							{#each r.events as e, i (i)}<li><span class="pt" aria-hidden="true"></span><div><b>{EVENT_TEXT[e.kind] ?? e.kind}</b></div><time>{fmtDateTime(e.created_at)}</time></li>{/each}
						</ol></section>
				{/if}
			{/if}
		</div>

		<aside class="rq-side" aria-label="RFQ details">
			<div class="card pad24">
				<h3>Details</h3>
				<dl class="kv" style="margin-top:12px;grid-template-columns:110px 1fr">
					<dt>Category</dt><dd>{r.category?.name ?? 'Not set'}</dd>
					<dt>Target price</dt><dd>{r.target_price ? fmtMoney(r.target_price, r.target_currency) : 'Not set'}</dd>
					<dt>Needed by</dt><dd>{r.delivery_by ? fmtDate(r.delivery_by) : 'Not set'}</dd>
					<dt>Payment</dt><dd>{r.payment_terms ?? 'Not set'}</dd>
					<dt>Visible to</dt><dd>{r.visibility === 'verified' ? 'Verified stores' : r.visibility === 'invited' ? 'Invited stores' : 'Private link'}</dd>
					<dt>Quotes</dt><dd>{r.quote_count}</dd>
				</dl>
				{#if r.specs}<hr class="hr" style="margin:14px 0" /><p class="sm" style="white-space:pre-wrap">{r.specs}</p>{/if}
				{#if r.attachments.length}
					<ul class="rq-files" style="margin-top:14px">
						{#each r.attachments as a (a.id)}<li><FileText size={18} weight="duotone" aria-hidden="true" /><span class="name">{a.name ?? 'File'}</span><button type="button" class="btn btn-o btn-sm" onclick={() => openFile(a.id)}>Open</button></li>{/each}
					</ul>
				{/if}
			</div>
		</aside>
	</div>
</div></div>

{#if selected.length >= 2 && tab === 'quotes'}
	<div class="rq-cmp" role="region" aria-label="Compare quotations"><span>{selected.length} quotations selected</span><button type="button" class="btn btn-p btn-sm" onclick={() => setTab('compare')}>Compare</button></div>
{/if}

<Dialog bind:open={dlgOpen} title={dlg === 'extend' ? 'Extend deadline' : dlg === 'close' ? 'Close this RFQ?' : dlg === 'cancel' ? 'Cancel this RFQ?' : dlg === 'link' ? 'New private link' : 'Answer the question'} {busy}>
	<div class="body">
		{#if err}<Alert variant="error">{err}</Alert>{/if}
		{#if dlg === 'extend'}
			<p class="muted sm">Stores that already quoted are told. The deadline can be 60 days after you posted at the latest.</p>
			<FormField label="New deadline" error={fieldErr.quotes_due_at}>
				{#snippet children({ id })}<div class="inp"><input {id} type="datetime-local" bind:value={extendTo} max={maxDue} /></div>{/snippet}
			</FormField>
		{:else if dlg === 'close'}
			<p>New quotations stop at once. Existing ones stay readable. This cannot be undone.</p>
		{:else if dlg === 'cancel'}
			<p>No store has quoted yet, so the RFQ is simply withdrawn.</p>
		{:else if dlg === 'link'}
			{#if linkOnce}
				<p class="rq-link">{linkOnce}</p>
				<p class="muted sm">This link is shown only now. The old link stopped working.</p>
				<div><Button size="sm" onclick={() => copy(linkOnce!)}>Copy link</Button></div>
			{:else}
				<p>This makes a new link and the old one stops working at once. The new link is shown one time.</p>
			{/if}
		{:else if dlg === 'answer' && answerFor}
			<p class="sm"><b>{answerFor.question}</b></p>
			<FormField label="Your answer" error={fieldErr.answer} count={[answerText.length, 1000]}>
				{#snippet children({ id, invalid })}<div class="inp ta" class:bad={invalid}><textarea {id} rows="4" bind:value={answerText} maxlength="1100"></textarea></div>{/snippet}
			</FormField>
			<label class="row g8"><Switch bind:checked={answerPublic} label="Show this answer to every store that quotes" />Show this answer to every store that quotes</label>
		{/if}
	</div>
	<footer>
		<Button variant="outline" onclick={() => (dlgOpen = false)} disabled={busy}>{linkOnce ? 'Done' : 'Not now'}</Button>
		{#if dlg === 'extend'}<Button loading={busy} onclick={extend}>Extend</Button>
		{:else if dlg === 'close'}<Button loading={busy} onclick={closeRfq}>Close RFQ</Button>
		{:else if dlg === 'cancel'}<Button loading={busy} onclick={cancelRfq}>Cancel RFQ</Button>
		{:else if dlg === 'link' && !linkOnce}<Button loading={busy} onclick={rotate}>Make new link</Button>
		{:else if dlg === 'answer'}<Button loading={busy} onclick={sendAnswer}>Send answer</Button>{/if}
	</footer>
</Dialog>

<style>
	.disabled { opacity: 0.55; pointer-events: none; }
</style>
