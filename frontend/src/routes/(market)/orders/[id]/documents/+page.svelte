<script lang="ts">
	import Disclosure from '$lib/ui/Disclosure.svelte';
	import Switch from '$lib/ui/Switch.svelte';
	import { invalidateAll } from '$app/navigation';
	import { onMount, tick } from 'svelte';
	import FileText from 'phosphor-svelte/lib/FileText';
	import Meta from '$lib/ui/market/Meta.svelte';
	import Button from '$lib/ui/Button.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import Field from '$lib/ui/rfq/FormField.svelte';
	import OrderHeader from '$lib/ui/orders/OrderHeader.svelte';
	import StatusChip from '$lib/ui/orders/StatusChip.svelte';
	import ConfirmDialog from '$lib/ui/orders/ConfirmDialog.svelte';
	import FileDrop from '$lib/ui/orders/FileDrop.svelte';
	import { live } from '$lib/chat/live.svelte';
	import { Act, openLink } from '$lib/orders/act.svelte';
	import { DOC_ISSUE_TEXT, DOC_NAMES, PHASES, PROVIDERS, RULES, dueText, shortDate } from '$lib/orders/format';
	import type { DocIssue, DocSlot } from '$lib/orders/types';

	let { data } = $props();
	const docs = $derived(data.docs);
	const o = $derived(data.d.order);
	const write = $derived(['owner', 'admin', 'sales'].includes(data.role ?? ''));
	const clock = $derived(new Date(data.d.server_time).getTime());
	const groups = $derived(
		(docs.phases.length ? docs.phases : ['before_shipping', 'at_shipping', 'at_arrival'])
			.map((p) => ({ phase: p, items: docs.items.filter((i) => i.phase === p) }))
			.filter((g) => g.items.length)
	);
	const done = (g: { items: DocSlot[] }) => g.items.filter((i) => i.status === 'done').length;
	const firstWork = $derived(groups.find((g) => g.items.some((i) => i.can_upload && i.status !== 'done'))?.phase ?? groups[0]?.phase);
	const issues = $derived(docs.items.flatMap((s) => s.issues.filter((i) => i.status === 'open').map((i) => ({ ...i, slot: s }))));
	const PARTY = new Set(['packing_list', 'commercial_invoice', 'bill_of_lading', 'letter_of_credit']);
	const QTY = new Set(['packing_list', 'commercial_invoice']);

	const act = new Act();
	const acc = new Act();
	let up = $state<DocSlot | null>(null);
	let upOpen = $state(false);
	let draft = $state(false);
	let issueDate = $state('');
	let ref = $state('');
	let parties = $state({ consignee: '', shipper: '', notify: '' });
	let hs = $state('');
	let qty = $state('');
	let unit = $state('');
	let ackIssues = $state(false);
	let token = $state<string | null>(null);
	let fname = $state<string | null>(null);
	let warnings = $state<Array<{ id: string; rule: string }>>([]);
	let cmp = $state<(DocIssue & { slot: DocSlot }) | null>(null);
	let cmpOpen = $state(false);
	let linkError = $state<string | null>(null);
	let zipBusy = $state(false);
	let zipError = $state<string | null>(null);
	let hl = $state<string | null>(data.slot);

	function start(s: DocSlot) {
		act.reset();
		up = s;
		token = fname = null;
		[draft, issueDate, ref, hs, ackIssues, warnings] = [false, '', '', '', false, []];
		parties = { consignee: '', shipper: '', notify: '' };
		qty = QTY.has(s.code) ? o.quantity : '';
		unit = QTY.has(s.code) ? o.unit : '';
		upOpen = true;
	}
	async function upload() {
		if (!up) return;
		const body: Record<string, unknown> = { file_token: token, is_draft: draft, issue_date: issueDate || null, reference_no: ref.trim() || null, ack_issues: ackIssues };
		if (PARTY.has(up.code)) body.parties = Object.fromEntries(Object.entries(parties).filter(([, v]) => v.trim()).map(([k, v]) => [k, v.trim()]));
		if (QTY.has(up.code)) Object.assign(body, { hs_code: hs.trim() || null, quantity: qty.trim() || null, unit: unit.trim() || null });
		const out = await act.run<{ warnings?: Array<{ id: string; rule: string }> }>('POST', `orders/${o.id}/documents/${up.code}/files`, body, 'Document uploaded');
		if (out) {
			warnings = out.warnings ?? [];
			if (!warnings.length) upOpen = false;
		}
	}
	async function accept(s: DocSlot) {
		await acc.run('POST', `order-documents/${s.id}/accept`, undefined, 'Accepted');
	}
	async function view(s: DocSlot) {
		if (s.file) linkError = await openLink(`order-document-files/${s.file.id}/link`);
	}
	async function understand(i: DocIssue) {
		if (await acc.run('POST', `order-document-issues/${i.id}/acknowledge`, undefined, 'Noted')) cmpOpen = false;
	}
	async function zip() {
		zipBusy = true;
		zipError = null;
		try {
			const r = await fetch(`/api/v1/orders/${o.id}/documents.zip`);
			if (!r.ok) {
				const j = await r.json().catch(() => null);
				zipError = j?.error?.code === 'ZIP_TOO_LARGE' ? 'Too large for one ZIP. Download the files one by one.' : 'The ZIP could not be made. Try again.';
				return;
			}
			void r.body?.cancel();
			location.assign(`/api/v1/orders/${o.id}/documents.zip`);
		} finally {
			setTimeout(() => (zipBusy = false), 3000);
		}
	}
	const detailRows = (d: DocIssue['detail']): Array<[string, string]> =>
		d && typeof d === 'object' ? Object.entries(d).map(([k, v]) => [k.replace(/_/g, ' '), typeof v === 'object' ? JSON.stringify(v) : String(v)]) : d ? [['', String(d)]] : [];
	const left = $derived(docs.progress.total - docs.progress.done);

	let wait: ReturnType<typeof setTimeout> | undefined;
	onMount(() => {
		if (hl) {
			void tick().then(() => document.getElementById(`slot-${hl}`)?.scrollIntoView({ block: 'center' }));
			setTimeout(() => (hl = null), 2000);
		}
		return live.on((e) => {
			if (!['document.updated', 'order.updated', 'resync'].includes(e.name)) return;
			if (e.data.order_id && e.data.order_id !== o.id) return;
			clearTimeout(wait);
			wait = setTimeout(() => void invalidateAll(), 400);
		});
	});
</script>

<Meta title="Documents · {o.number}" description="Order documents." noindex />

<div class="rq-page od-page"><div class="wrap">
	<OrderHeader order={o} tab="documents" role={data.role} />
	<div class="od-grid">
		<div class="od-main">
			<section class="card od-card" aria-label="Progress">
				<div class="row" style="justify-content:space-between;flex-wrap:wrap">
					<div><span class="od-big od-num">{docs.progress.done}/{docs.progress.total}</span> <span class="od-note">{left} {left === 1 ? 'document' : 'documents'} still to come</span></div>
					<Button variant="outline" loading={zipBusy} disabled={!docs.progress.done} onclick={() => void zip()}>Download all as ZIP</Button>
				</div>
				<div class="od-bar" role="progressbar" aria-valuenow={docs.progress.done} aria-valuemin="0" aria-valuemax={docs.progress.total} aria-label="Documents ready"><i style="transform:scaleX({docs.progress.total ? docs.progress.done / docs.progress.total : 0})"></i></div>
				{#if zipError}<Alert variant="error">{zipError}</Alert>{/if}
				{#if linkError}<Alert variant="error">{linkError}</Alert>{/if}
				{#if acc.error}<Alert variant="error">{acc.error}</Alert>{/if}
			</section>

			{#each issues as i (i.id)}
				<div class="od-banner warn" role="alert"><span><b>{DOC_NAMES[i.slot.code] ?? i.slot.code}:</b> {DOC_ISSUE_TEXT[i.rule] ?? RULES[i.rule] ?? i.rule}</span><Button variant="outline" onclick={() => { cmp = i; acc.reset(); cmpOpen = true; }}>Review</Button></div>
			{/each}

			{#each groups as g (g.phase)}
				<Disclosure open={g.phase === firstWork}>
					{#snippet head()}<span>{PHASES[g.phase] ?? g.phase}</span><span class="od-note">{done(g)} of {g.items.length} done</span>{/snippet}
					{#each g.items as s (s.id)}
						{@const due = dueText(s.due_at, clock)}
						<div class="od-doc" id="slot-{s.id}" class:hl={hl === s.id}>
							<span><b>{DOC_NAMES[s.code] ?? s.code}</b>{#if !s.required}<small>Only if needed</small>{/if}<small>{#if s.file}v{s.file.version} · {s.file.file_name}{:else if s.status !== 'done'}{due.text}{/if}</small></span>
							<span class="prov od-note">{PROVIDERS[s.provider] ?? s.provider}</span>
							<StatusChip kind="doc" status={s.status} />
							<span class="od-actions">
								{#if s.file}<Button variant="outline" size="sm" onclick={() => void view(s)}><FileText size={14} aria-hidden="true" weight="duotone" /> View</Button>{/if}
								{#if s.needs_acceptance && s.file && write && !(o.my_side === 'buyer' ? s.file.accepted_by_buyer : s.file.accepted_by_seller)}<Button size="sm" onclick={() => void accept(s)} loading={acc.busy}>Accept</Button>{/if}
								{#if s.can_upload && write && !['completed', 'cancelled'].includes(o.status)}<Button variant={s.file ? 'outline' : 'primary'} size="sm" onclick={() => start(s)}>{s.file ? 'Replace' : 'Upload'}</Button>{/if}
							</span>
						</div>
					{/each}
				</Disclosure>
			{/each}
		</div>
		<aside class="od-side">
			<section class="card od-card tint"><h3>What customs ask for</h3><p class="od-note">{docs.customs_checklist}</p><p class="od-note">Your clearing agent has the final list.</p></section>
			<section class="card od-card"><h3>Rules we check</h3><ul class="plain"><li>Names and addresses are identical.</li><li>HS code and quantity match the order.</li><li>Dates are in order.</li></ul></section>
		</aside>
	</div>
</div></div>

<ConfirmDialog bind:open={upOpen} title={`${up?.file ? 'Replace' : 'Upload'} ${up ? (DOC_NAMES[up.code] ?? up.code).toLowerCase() : ''}`} confirm={warnings.length ? 'Done' : act.code === 'ISSUES_OPEN' ? 'Upload anyway' : 'Upload'} busy={act.busy} error={act.error} requestId={act.requestId} disabled={!token && !warnings.length} onconfirm={() => (warnings.length ? (upOpen = false) : void upload())}>
	{#if warnings.length}
		<Alert variant="warning">Uploaded. We found {warnings.length === 1 ? 'a warning' : 'warnings'}: {warnings.map((w) => RULES[w.rule] ?? w.rule).join(', ')}. You can fix it with a new version.</Alert>
	{:else}
		<FileDrop purpose="document" label="File" accept=".pdf,.jpg,.jpeg,.png,.docx,.xlsx" maxMb={15} bind:token bind:name={fname} error={act.fields.file_token} />
		<label class="row g8"><Switch bind:checked={draft} label="This is a draft" /> This is a draft</label>
		<div class="od-two">
			<Field label="Issue date" optional error={act.fields.issue_date}>{#snippet children({ id })}<div class="inp"><input {id} type="date" max={new Date().toISOString().slice(0, 10)} bind:value={issueDate} /></div>{/snippet}</Field>
			<Field label="Reference number" optional error={act.fields.reference_no}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={ref} maxlength="60" autocomplete="off" /></div>{/snippet}</Field>
		</div>
		{#if up && PARTY.has(up.code)}
			<Field label="Consignee" optional hint="Type it exactly as printed on the document" error={act.fields['parties']}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={parties.consignee} maxlength="120" autocomplete="off" /></div>{/snippet}</Field>
			<div class="od-two">
				<Field label="Shipper" optional hint="Exactly as printed">{#snippet children({ id })}<div class="inp"><input {id} bind:value={parties.shipper} maxlength="120" autocomplete="off" /></div>{/snippet}</Field>
				<Field label="Notify party" optional hint="Exactly as printed">{#snippet children({ id })}<div class="inp"><input {id} bind:value={parties.notify} maxlength="120" autocomplete="off" /></div>{/snippet}</Field>
			</div>
		{/if}
		{#if up && QTY.has(up.code)}
			<div class="od-three">
				<Field label="HS code" optional error={act.fields.hs_code}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={hs} maxlength="20" inputmode="numeric" autocomplete="off" /></div>{/snippet}</Field>
				<Field label="Quantity" optional error={act.fields.quantity}>{#snippet children({ id })}<div class="inp"><input {id} inputmode="decimal" bind:value={qty} autocomplete="off" /></div>{/snippet}</Field>
				<Field label="Unit" optional>{#snippet children({ id })}<div class="inp"><input {id} bind:value={unit} maxlength="20" /></div>{/snippet}</Field>
			</div>
		{/if}
		{#if act.code === 'ISSUES_OPEN'}<label class="row g8"><input type="checkbox" bind:checked={ackIssues} /> I understand and want to upload anyway</label>{/if}
	{/if}
</ConfirmDialog>

<ConfirmDialog bind:open={cmpOpen} title="Check this document" confirm="I understand" busy={acc.busy} error={acc.error} onconfirm={() => cmp && void understand(cmp)}>
	{#if cmp}
		<p><b>{DOC_NAMES[cmp.slot.code] ?? cmp.slot.code}:</b> {DOC_ISSUE_TEXT[cmp.rule] ?? cmp.rule}</p>
		{#if detailRows(cmp.detail).length}<dl class="kv">{#each detailRows(cmp.detail) as [k, v] (k + v)}<dt>{k}</dt><dd class="od-mono">{v}</dd>{/each}</dl>{/if}
		{#if cmp.slot.can_upload && write}<Button variant="outline" onclick={() => { cmpOpen = false; if (cmp) start(cmp.slot); }}>Upload a new version</Button>{/if}
	{/if}
</ConfirmDialog>
