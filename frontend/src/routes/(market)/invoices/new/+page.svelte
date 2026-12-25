<script lang="ts">
	import { goto, beforeNavigate } from '$app/navigation';
	import { untrack } from 'svelte';
	import Switch from '$lib/ui/Switch.svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	import Field from '$lib/ui/rfq/FormField.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import Dialog from '$lib/ui/rfq/Dialog.svelte';
	import Paper, { type PaperDoc } from '$lib/ui/m5/Paper.svelte';
	import ItemsEditor, { type Row } from '$lib/ui/m5/ItemsEditor.svelte';
	import { call, ApiFail, describe } from '$lib/rfq/client';
	import { Act } from '$lib/orders/act.svelte';
	import { planLimit } from '$lib/m5/plan.svelte';
	import { PLAN_CODES, INCOTERMS, SWATCHES, DOC_NAMES, M5_MESSAGES, cleanDecimal, parseEmails } from '$lib/m5/format';
	import { TERMS, formatMoney } from '$lib/orders/format';
	import type { Calc, InvoiceFull } from '$lib/m5/types';

	let { data } = $props();
	const todayIso = new Date().toISOString().slice(0, 10);

	// ---- state ----
	let inv = $state<InvoiceFull | null>(untrack(() => data.draft));
	let step = $state(untrack(() => (data.draft ? 2 : 1)));
	let docType = $state<'proforma' | 'commercial'>('proforma');
	let orderId = $state<string>(untrack(() => data.orderId ?? data.draft?.order_id ?? ''));
	let creating = $state(false);
	let startError = $state<string | null>(null);
	let tab = $state<'form' | 'preview'>('form');

	interface Form {
		issue_date: string; valid_until: string; due_date: string; bill_to_name: string; bill_to_address: string; bill_to_tax_no: string;
		incoterm: string; incoterm_place: string; payment_terms_code: string; port_of_loading: string; lead_time_days: string;
		freight: string; insurance: string; discount: string; terms_text: string; template: string; accent_color: string;
		show_qr: boolean; show_signature: boolean; signatory_name: string; remind_before_days: string;
		total_differs_reason: string; ack: boolean; items: Row[];
	}
	const blankRow = (): Row => ({ description: '', hs_code: '', quantity: '', unit: 'MT', unit_price: '' });
	function fromInvoice(i: InvoiceFull | null): Form {
		return {
			issue_date: i?.issue_date?.slice(0, 10) ?? todayIso, valid_until: i?.valid_until?.slice(0, 10) ?? '', due_date: i?.due_date?.slice(0, 10) ?? '',
			bill_to_name: i?.bill_to_name ?? '', bill_to_address: i?.bill_to_address ?? '', bill_to_tax_no: i?.bill_to_tax_no ?? '',
			incoterm: i?.incoterm ?? '', incoterm_place: i?.incoterm_place ?? '', payment_terms_code: i?.payment_terms_code ?? '',
			port_of_loading: i?.port_of_loading ?? '', lead_time_days: i?.lead_time_days ? String(i.lead_time_days) : '',
			freight: i?.freight ?? '', insurance: i?.insurance ?? '', discount: i?.discount ?? '', terms_text: i?.terms_text ?? '',
			template: i?.template ?? data.settings?.default_template ?? 'classic', accent_color: i?.accent_color ?? data.settings?.accent_color ?? '',
			show_qr: i?.show_qr ?? true, show_signature: i?.show_signature ?? false, signatory_name: i?.signatory_name ?? '',
			remind_before_days: i?.remind_before_days ? String(i.remind_before_days) : '', total_differs_reason: i?.total_differs_reason ?? '', ack: !!i?.total_differs_reason,
			items: i?.items?.length ? i.items.map((x) => ({ description: x.description, hs_code: x.hs_code ?? '', quantity: x.quantity, unit: x.unit, unit_price: x.unit_price })) : [blankRow()]
		};
	}
	let form = $state<Form>(untrack(() => fromInvoice(data.draft)));
	let calc = $state<Calc | null>(null);
	let calcState = $state<'idle' | 'running' | 'error'>('idle');
	let dirty = $state(false);
	let saving = $state(false);
	let fieldErrors = $state<Record<string, string>>({});
	let banner = $state<string | null>(null);
	let differs = $state(untrack(() => !!data.draft?.total_differs_reason));
	let conflict = $state<InvoiceFull | null>(null);
	let confirmLeave = $state(false);

	const order = $derived(data.orders.find((o) => o.id === (inv?.order_id ?? orderId)));
	const currency = $derived(inv?.currency ?? order?.currency ?? 'USD');
	const isProforma = $derived((inv?.doc_type ?? docType) === 'proforma');
	const features = $derived((data.settings?.features ?? {}) as Record<string, unknown>);
	const templates = $derived((features.templates as string[] | undefined) ?? ['classic']);
	const sectionErrors = (prefix: string[]) => Object.keys(fieldErrors).filter((k) => prefix.some((p) => k === p || k.startsWith(p + '.'))).length;
	const errCount = $derived({
		details: sectionErrors(['issue_date', 'valid_until', 'due_date']),
		client: sectionErrors(['bill_to_name', 'bill_to_address', 'bill_to_tax_no']),
		items: sectionErrors(['items']),
		charges: sectionErrors(['incoterm', 'incoterm_place', 'freight', 'insurance', 'discount', 'payment_terms_code', 'port_of_loading', 'lead_time_days', 'terms_text', 'total_differs_reason'])
	});

	// ---- calculate: 400 ms pause, newest answer only ----
	let calcTimer: ReturnType<typeof setTimeout> | undefined;
	let calcAbort: AbortController | undefined;
	let calcSeq = 0;
	function body(): Record<string, unknown> | null {
		const items = form.items.map((r) => ({ description: r.description.trim(), hs_code: r.hs_code.trim() || null, quantity: cleanDecimal(r.quantity), unit: r.unit, unit_price: cleanDecimal(r.unit_price) }));
		if (items.some((i) => i.description.length < 2 || !i.quantity || !i.unit_price)) return null;
		return { currency, incoterm: form.incoterm || null, freight: cleanDecimal(form.freight) || null, insurance: cleanDecimal(form.insurance) || null, discount: cleanDecimal(form.discount) || null, items };
	}
	function touch() {
		dirty = true;
		clearTimeout(calcTimer);
		calcTimer = setTimeout(() => void recalc(), 400);
		clearTimeout(saveTimer);
		saveTimer = setTimeout(() => void save(true), 5000);
	}
	async function recalc() {
		const b = body();
		if (!b) return;
		calcAbort?.abort();
		const mine = ++calcSeq;
		calcAbort = new AbortController();
		calcState = 'running';
		try {
			const res = await fetch('/api/v1/invoices/calculate', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(b), signal: calcAbort.signal });
			if (mine !== calcSeq) return;
			if (!res.ok) throw new Error('calc');
			calc = (await res.json()) as Calc;
			calcState = 'idle';
		} catch (e) {
			if ((e as Error).name === 'AbortError') return;
			if (mine === calcSeq) calcState = 'error';
		}
	}
	$effect(() => {
		if (step === 2 && !calc && inv) untrack(() => void recalc());
	});

	// ---- save ----
	let saveTimer: ReturnType<typeof setTimeout> | undefined;
	function payload() {
		const n = (s: string) => (s.trim() === '' ? null : s.trim());
		return {
			version: inv!.version, issue_date: n(form.issue_date), valid_until: isProforma ? n(form.valid_until) : null, due_date: isProforma ? null : n(form.due_date),
			bill_to_name: n(form.bill_to_name), bill_to_address: n(form.bill_to_address), bill_to_tax_no: n(form.bill_to_tax_no),
			incoterm: n(form.incoterm), incoterm_place: n(form.incoterm_place), payment_terms_code: n(form.payment_terms_code), port_of_loading: n(form.port_of_loading),
			lead_time_days: form.lead_time_days ? Number(form.lead_time_days) : null, freight: cleanDecimal(form.freight) || null, insurance: cleanDecimal(form.insurance) || null,
			discount: cleanDecimal(form.discount) || null, terms_text: n(form.terms_text), template: form.template, accent_color: n(form.accent_color), show_qr: form.show_qr,
			show_signature: form.show_signature, signatory_name: n(form.signatory_name), remind_before_days: form.remind_before_days ? Number(form.remind_before_days) : null,
			ack_total_differs: differs ? form.ack : null, total_differs_reason: differs ? n(form.total_differs_reason) : null,
			items: form.items.map((r) => ({ description: r.description.trim(), hs_code: r.hs_code.trim() || null, quantity: cleanDecimal(r.quantity) || r.quantity, unit: r.unit, unit_price: cleanDecimal(r.unit_price) || r.unit_price }))
		};
	}
	/** Saves the draft. Returns true when the server stored it. */
	async function save(quiet = false, force = false): Promise<boolean> {
		if (!inv || saving) return false;
		clearTimeout(saveTimer);
		saving = true;
		if (!quiet) banner = null;
		try {
			const out = await call<InvoiceFull>('PATCH', `invoices/${inv.id}`, payload());
			inv = out;
			dirty = false;
			fieldErrors = {};
			return true;
		} catch (e) {
			handleSaveError(e, quiet, force);
			return false;
		} finally {
			saving = false;
		}
	}
	function handleSaveError(e: unknown, quiet: boolean, _force: boolean) {
		if (!(e instanceof ApiFail)) return;
		if (e.code === 'VERSION_CONFLICT') {
			void call<InvoiceFull>('GET', `invoices/${inv!.id}`).then((fresh) => (conflict = fresh)).catch(() => (banner = describe(e)));
			return;
		}
		if (e.code === 'NOT_FOUND') { banner = 'This draft no longer exists.'; inv = null; return; }
		if (PLAN_CODES.has(e.code)) { planLimit.show(e.code, e.message, e.extra); return; }
		if (e.code === 'TOTAL_DIFFERS_FROM_ORDER') differs = true;
		if (quiet && e.status === 422) { fieldErrors = e.fields; return; }
		fieldErrors = e.fields;
		banner = M5_MESSAGES[e.code] ?? describe(e);
	}
	async function reloadConflict() {
		if (!conflict) return;
		inv = conflict;
		form = fromInvoice(conflict);
		conflict = null;
		dirty = false;
		calc = null;
		void recalc();
	}
	async function keepMine() {
		if (!conflict || !inv) return;
		inv = { ...inv, version: conflict.version };
		conflict = null;
		await save();
	}

	// ---- step 1: create the draft ----
	async function createDraft() {
		if (!orderId || creating) return;
		creating = true;
		startError = null;
		try {
			const out = await call<InvoiceFull>('POST', 'invoices', { doc_type: docType, order_id: orderId }, { 'idempotency-key': crypto.randomUUID() });
			inv = out;
			form = fromInvoice(out);
			step = 2;
			await goto(`/invoices/new?draft=${out.id}`, { replaceState: true, noScroll: true, keepFocus: true });
			void recalc();
		} catch (e) {
			if (e instanceof ApiFail && PLAN_CODES.has(e.code)) planLimit.show(e.code, e.message, e.extra);
			else startError = e instanceof ApiFail ? (M5_MESSAGES[e.code] ?? describe(e)) : describe(e);
		} finally {
			creating = false;
		}
	}

	// ---- send ----
	let sendOpen = $state(false);
	const sendAct = new Act();
	let extraRaw = $state('');
	let message = $state('');
	let sent = $state<{ id: string; number: string; total: string; currency: string } | null>(null);
	const extra = $derived(parseEmails(extraRaw));
	async function openSend() {
		banner = null;
		if (!(await save())) return;
		message = inv?.message_text ?? '';
		sendAct.reset();
		sendOpen = true;
	}
	async function doSend() {
		if (!inv) return;
		const out = await sendAct.run<{ id: string; number: string; total: string; currency: string }>('POST', `invoices/${inv.id}/send`, { extra_emails: extra.good.slice(0, 3), message_text: message.trim() || null });
		if (out) { sent = out; dirty = false; }
		else if (sendAct.code === 'TOTAL_DIFFERS_FROM_ORDER') { sendOpen = false; differs = true; banner = M5_MESSAGES.TOTAL_DIFFERS_FROM_ORDER; }
		else if (sendAct.code === 'NOT_FOUND') { sendOpen = false; inv = null; }
	}
	async function previewPdf() {
		if (!inv || !(await save())) return;
		const res = await fetch(`/api/v1/invoices/${inv.id}/preview.pdf`);
		if (!res.ok) { banner = res.status === 503 ? M5_MESSAGES.PDF_FAILED : 'We could not make the preview. Try again.'; return; }
		const url = URL.createObjectURL(await res.blob());
		window.open(url, '_blank', 'noopener');
		setTimeout(() => URL.revokeObjectURL(url), 60_000);
	}

	// ---- leaving ----
	beforeNavigate((nav) => {
		if (dirty && !sent && !confirmLeave && nav.type !== 'leave' && nav.to?.url.pathname !== '/invoices/new') {
			nav.cancel();
			confirmLeave = true;
		}
	});
	$effect(() => {
		const warn = (e: BeforeUnloadEvent) => { if (dirty && !sent) e.preventDefault(); };
		window.addEventListener('beforeunload', warn);
		return () => window.removeEventListener('beforeunload', warn);
	});

	const paper = $derived<PaperDoc>({
		doc_type: inv?.doc_type ?? docType, number: inv?.number ?? null, currency, issue_date: form.issue_date || null, valid_until: form.valid_until || null, due_date: form.due_date || null,
		issuer: data.issuer, order_number: order?.number ?? null, bill_to_name: form.bill_to_name, bill_to_address: form.bill_to_address, bill_to_tax_no: form.bill_to_tax_no || null,
		incoterm: form.incoterm || null, incoterm_place: form.incoterm_place || null, payment_terms_code: form.payment_terms_code || null, port_of_loading: form.port_of_loading || null,
		lead_time_days: form.lead_time_days ? Number(form.lead_time_days) : null,
		items: form.items.map((r, i) => ({ description: r.description, hs_code: r.hs_code || null, quantity: r.quantity, unit: r.unit, unit_price: r.unit_price, amount: calc?.amounts[i] })),
		subtotal: calc?.subtotal ?? inv?.subtotal ?? null, freight: calc?.freight ?? null, insurance: calc?.insurance ?? null, discount: calc?.discount ?? null, total: calc?.total ?? inv?.total ?? null,
		total_words: calc?.total_words ?? null, terms_text: form.terms_text || null, template: form.template, accent_color: form.accent_color || null, credit_reason: inv?.credit_reason
	});
	const freightOn = $derived(calc ? calc.freight_allowed : (inv?.freight_allowed ?? true));
	const insuranceOn = $derived(calc ? calc.insurance_allowed : (inv?.insurance_allowed ?? true));
	const locked = (what: string) => !features[what];
</script>

<Meta title={inv ? 'Edit invoice' : 'New invoice'} description="Create an invoice from an order." noindex />

<div class="rq-page od-page"><div class="wrap">
	<nav class="crumb" aria-label="Breadcrumb"><a href="/">Home</a><span aria-hidden="true">›</span><a href="/invoices">Invoices</a><span aria-hidden="true">›</span><b>{inv ? 'Edit draft' : 'New invoice'}</b></nav>

	{#if sent}
		<div class="card od-card ok" style="align-items:flex-start">
			<div class="ph">
			<h1 style="font-size:24px">Invoice sent</h1>
			</div>
			<p><b>{sent.number}</b> for <b>{formatMoney(sent.total, sent.currency)}</b> was sent to the client. A PDF copy is kept on the invoice and on the order.</p>
			<div class="row g8"><a class="btn btn-p" href="/invoices/{sent.id}">View invoice</a><a class="btn btn-o" href="/invoices">All invoices</a></div>
		</div>
	{:else if step === 1}
		<div class="od-head"><div><h1>New invoice</h1><p>Step 1 of 3. Choose the order. The server fills the draft from it.</p></div></div>
		{#if startError}<Alert variant="error">{startError}</Alert>{/if}
		<div class="card od-card">
			<h2>Document</h2>
			<div class="row g8" role="radiogroup" aria-label="Document type">
				{#each [['proforma', 'Proforma invoice'], ['commercial', 'Commercial invoice']] as [v, label] (v)}
					<label class="iv-opt"><input type="radio" name="dt" value={v} bind:group={docType} /><span><b>{label}</b></span></label>
				{/each}
			</div>
			<p class="od-note">A credit note starts from a sent invoice, not here.</p>
			<h2>Order</h2>
			{#if !data.orders.length}
				<p>No orders to invoice yet. Orders start when a buyer accepts an offer.</p>
			{:else}
				<div class="iv-pick" role="radiogroup" aria-label="Order">
					{#each data.orders as o (o.id)}
						<label class="iv-opt"><input type="radio" name="order" value={o.id} bind:group={orderId} />
							<span style="flex:1"><b>{o.number}</b> · <span dir="auto">{o.buyer}</span><br /><small class="od-note">{o.product_title}</small></span>
							<span class="od-num"><b>{formatMoney(o.total, o.currency)}</b>{#if (docType === 'proforma' ? o.has_proforma : o.has_commercial)}<br /><small class="od-note">Has an invoice</small>{/if}</span>
						</label>
					{/each}
				</div>
			{/if}
			<div><button class="btn btn-p" type="button" disabled={!orderId || creating} onclick={createDraft}>{creating ? 'Creating…' : 'Continue'}</button></div>
		</div>
	{:else if !inv}
		<div class="card rq-empty"><h2>This draft no longer exists</h2><p>It may have been deleted by a teammate.</p><a class="btn btn-p" href="/invoices">Back to invoices</a></div>
	{:else}
		<div class="od-head">
			<div><h1>{DOC_NAMES[inv.doc_type]}</h1><p>Step 2 of 3. Review the details. Number is assigned when you send.</p></div>
			<div class="od-actions">
				<button class="btn btn-o" type="button" disabled={saving} onclick={() => save()}>{saving ? 'Saving…' : dirty ? 'Save draft' : 'Saved'}</button>
				<button class="btn btn-o" type="button" onclick={previewPdf}>Preview PDF</button>
				<button class="btn btn-p" type="button" disabled={saving || calcState === 'running'} onclick={openSend}>Send to client</button>
			</div>
		</div>
		{#if banner}<div style="margin-bottom:12px" role="alert"><Alert variant="error">{banner}</Alert></div>{/if}
		<div class="row g8 hide-lg" style="margin-bottom:12px">
			<button class="btn {tab === 'form' ? 'btn-p' : 'btn-o'} btn-sm" type="button" onclick={() => (tab = 'form')}>Form</button>
			<button class="btn {tab === 'preview' ? 'btn-p' : 'btn-o'} btn-sm" type="button" onclick={() => (tab = 'preview')}>Preview</button>
		</div>
		<div class="iv-build">
			<div class="iv-form" style:display={tab === 'preview' ? 'none' : undefined} class:show-lg={true}>
				<section class="card iv-sec" aria-labelledby="s1"><header><span class="no">1</span><h2 id="s1">Invoice details{errCount.details ? `, ${errCount.details} errors` : ''}</h2>{#if errCount.details}<span class="ec">{errCount.details}</span>{/if}</header>
					<div class="iv-grid3">
						<Field label="Issue date" error={fieldErrors.issue_date}>{#snippet children({ id })}<div class="inp"><input {id} type="date" bind:value={form.issue_date} max={todayIso} onchange={touch} /></div>{/snippet}</Field>
						{#if isProforma}
							<Field label="Valid until" error={fieldErrors.valid_until}>{#snippet children({ id })}<div class="inp"><input {id} type="date" bind:value={form.valid_until} min={form.issue_date} onchange={touch} /></div>{/snippet}</Field>
						{:else}
							<Field label="Due date" error={fieldErrors.due_date}>{#snippet children({ id })}<div class="inp"><input {id} type="date" bind:value={form.due_date} min={form.issue_date} onchange={touch} /></div>{/snippet}</Field>
						{/if}
						<Field label="Order">{#snippet children({ id })}<div class="inp"><input {id} value={order?.number ?? ''} readonly /></div>{/snippet}</Field>
					</div>
					<p class="od-note">Invoice number: assigned when you send.</p>
				</section>

				<section class="card iv-sec" aria-labelledby="s2"><header><span class="no">2</span><h2 id="s2">Client{errCount.client ? `, ${errCount.client} errors` : ''}</h2>{#if errCount.client}<span class="ec">{errCount.client}</span>{/if}</header>
					<Field label="Billing name" error={fieldErrors.bill_to_name}>{#snippet children({ id, invalid })}<div class="inp" class:bad={invalid}><input {id} bind:value={form.bill_to_name} oninput={touch} maxlength="200" dir="auto" /></div>{/snippet}</Field>
					<Field label="Billing address" error={fieldErrors.bill_to_address} count={[form.bill_to_address.length, 500]}>{#snippet children({ id, invalid })}<div class="inp ta" class:bad={invalid}><textarea {id} bind:value={form.bill_to_address} oninput={touch} maxlength="500" rows="3" dir="auto"></textarea></div>{/snippet}</Field>
					<Field label="Tax or VAT number" optional error={fieldErrors.bill_to_tax_no}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={form.bill_to_tax_no} oninput={touch} maxlength="64" /></div>{/snippet}</Field>
				</section>

				<section class="card iv-sec" aria-labelledby="s3"><header><span class="no">3</span><h2 id="s3">Items{errCount.items ? `, ${errCount.items} errors` : ''}</h2>{#if errCount.items}<span class="ec">{errCount.items}</span>{/if}</header>
					<ItemsEditor bind:items={form.items} {currency} amounts={calc?.amounts} errors={fieldErrors} onchange={touch} />
				</section>

				<section class="card iv-sec" aria-labelledby="s4"><header><span class="no">4</span><h2 id="s4">Charges and terms{errCount.charges ? `, ${errCount.charges} errors` : ''}</h2>{#if errCount.charges}<span class="ec">{errCount.charges}</span>{/if}</header>
					<div class="iv-grid2">
						<Field label="Incoterm" error={fieldErrors.incoterm}>{#snippet children({ id })}<div class="inp"><select {id} bind:value={form.incoterm} onchange={touch}><option value="">Choose</option>{#each INCOTERMS as t (t)}<option>{t}</option>{/each}</select></div>{/snippet}</Field>
						<Field label="Place" error={fieldErrors.incoterm_place}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={form.incoterm_place} oninput={touch} maxlength="120" /></div>{/snippet}</Field>
						<Field label="Freight ({currency})" error={fieldErrors.freight} hint={freightOn ? undefined : 'Included in the price'}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={form.freight} oninput={touch} inputmode="decimal" disabled={!freightOn} /></div>{/snippet}</Field>
						<Field label="Insurance ({currency})" error={fieldErrors.insurance} hint={insuranceOn ? undefined : 'Included in the price'}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={form.insurance} oninput={touch} inputmode="decimal" disabled={!insuranceOn} /></div>{/snippet}</Field>
						<Field label="Discount ({currency})" error={fieldErrors.discount}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={form.discount} oninput={touch} inputmode="decimal" /></div>{/snippet}</Field>
						<Field label="Payment terms" error={fieldErrors.payment_terms_code}>{#snippet children({ id })}<div class="inp"><select {id} bind:value={form.payment_terms_code} onchange={touch}><option value="">Choose</option>{#each Object.entries(TERMS) as [k, v] (k)}<option value={k}>{v}</option>{/each}</select></div>{/snippet}</Field>
						<Field label="Port of loading" optional error={fieldErrors.port_of_loading}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={form.port_of_loading} oninput={touch} maxlength="120" /></div>{/snippet}</Field>
						<Field label="Lead time (days)" optional error={fieldErrors.lead_time_days}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={form.lead_time_days} oninput={touch} inputmode="numeric" maxlength="3" /></div>{/snippet}</Field>
					</div>
					<Field label="Terms" optional error={fieldErrors.terms_text} count={[form.terms_text.length, 1200]}>{#snippet children({ id })}<div class="inp ta"><textarea {id} bind:value={form.terms_text} oninput={touch} maxlength="1200" rows="3" dir="auto"></textarea></div>{/snippet}</Field>
					{#if differs}
						<Alert variant="warning">The total is different from the order. Say why, and confirm it.</Alert>
						<Field label="Reason" error={fieldErrors.total_differs_reason} count={[form.total_differs_reason.length, 300]}>{#snippet children({ id })}<div class="inp ta"><textarea {id} bind:value={form.total_differs_reason} oninput={touch} maxlength="300" rows="2"></textarea></div>{/snippet}</Field>
						<label class="chk"><input type="checkbox" bind:checked={form.ack} onchange={touch} /><span class="bx"></span><span>I confirm the total</span></label>
					{/if}
					<div class="iv-tot" class:busy={calcState === 'running'} aria-live="polite">
						<div><span>Subtotal</span><span>{calc ? formatMoney(calc.subtotal, currency) : '—'}</span></div>
						{#if calc && Number(calc.freight)}<div><span>Freight</span><span>{formatMoney(calc.freight, currency)}</span></div>{/if}
						{#if calc && Number(calc.insurance)}<div><span>Insurance</span><span>{formatMoney(calc.insurance, currency)}</span></div>{/if}
						{#if calc && Number(calc.discount)}<div><span>Discount</span><span>−{formatMoney(calc.discount, currency)}</span></div>{/if}
						<div class="t"><span>Total</span><span>{calc ? formatMoney(calc.total, currency) : '—'}</span></div>
						{#if calc}<small>{calc.total_words}</small>{/if}
						{#if calcState === 'error'}<small style="color:var(--bad)">Could not calculate. <button type="button" class="linkbtn" onclick={recalc}>Try again</button></small>{/if}
					</div>
				</section>

				<section class="card iv-sec" aria-labelledby="s5"><header><span class="no">5</span><h2 id="s5">Template</h2></header>
					<div class="row g8" role="radiogroup" aria-label="Template" style="flex-wrap:wrap">
						{#each ['classic', 'modern', 'minimal'] as t (t)}
							<label class="iv-opt" class:lock={!templates.includes(t)}><input type="radio" name="tpl" value={t} checked={form.template === t}
								onchange={() => { if (!templates.includes(t)) { planLimit.show('PLAN_FEATURE', 'This template is not part of your plan.', { feature: 'templates' }); form.template = templates[0] ?? 'classic'; } else { form.template = t; touch(); } }} />
								<span><b style="text-transform:capitalize">{t}</b>{#if !templates.includes(t)}<br /><small class="od-note">Pro plan needed</small>{/if}</span></label>
						{/each}
					</div>
					<div><span class="lbl">Accent colour{#if locked('accent')} <small class="od-note">(Pro plan needed)</small>{/if}</span>
						<div class="iv-sw" role="radiogroup" aria-label="Accent colour">
							{#each SWATCHES as c (c)}<label style="background:{c}" title={c}><input type="radio" name="acc" value={c} checked={form.accent_color === c} onchange={() => { if (locked('accent')) { planLimit.show('PLAN_FEATURE', 'Accent colours are not part of your plan.', { feature: 'accent' }); } else { form.accent_color = c; touch(); } }} aria-label="Colour {c}" />{#if form.accent_color === c}✓{/if}</label>{/each}
						</div>
					</div>
					<label class="row g8"><Switch checked={form.show_qr} label="Show a QR code" onchange={(v) => { form.show_qr = v; touch(); }} /><span>Show a QR code that opens the verification page</span></label>
					<label class="row g8"><Switch checked={form.show_signature} label="Add signature" onchange={(v) => { if (locked('signature')) { planLimit.show('PLAN_FEATURE', 'Signatures are not part of your plan.', { feature: 'signature' }); } else { form.show_signature = v; touch(); } }} /><span>Add signature{locked('signature') ? ' (Pro plan needed)' : ''}</span></label>
					{#if form.show_signature}<Field label="Signatory name" error={fieldErrors.signatory_name}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={form.signatory_name} oninput={touch} maxlength="120" /></div>{/snippet}</Field>{/if}
					<p class="od-note">Logo, signature and stamp are set in <a href="/account/plan">your invoice settings</a>.</p>
				</section>

				<section class="card iv-sec" aria-labelledby="s6"><header><span class="no">6</span><h2 id="s6">Reminder</h2></header>
					<Field label="Remind the client (days before the date)" optional error={fieldErrors.remind_before_days}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={form.remind_before_days} oninput={touch} inputmode="numeric" maxlength="2" placeholder="1 to 14" /></div>{/snippet}</Field>
				</section>
			</div>
			<aside class="iv-prev" aria-label="Preview" style:display={tab === 'form' ? undefined : 'block'} class:hide-preview-sm={tab === 'form'}>
				<Paper doc={paper} busy={calcState === 'running'} />
				<p class="od-note">A close copy. “Preview PDF” shows the exact file.</p>
			</aside>
		</div>
		<div class="iv-bar"><button class="btn btn-o" type="button" style="flex:1" disabled={saving} onclick={() => save()}>Save draft</button><button class="btn btn-p" type="button" style="flex:1" disabled={saving || calcState === 'running'} onclick={openSend}>Send</button></div>
	{/if}
</div></div>

<Dialog bind:open={sendOpen} title="Send invoice" busy={sendAct.busy}>
	<form onsubmit={(e) => { e.preventDefault(); void doSend(); }}>
		<div class="body">
			{#if sendAct.error}<div role="alert"><Alert variant="error">{sendAct.error}{#if sendAct.requestId}<br /><small>Error code: <span class="od-mono">{sendAct.requestId}</span></small>{/if}</Alert></div>{/if}
			<p>The client company gets this invoice in the app and by email. The number is given when you press send.</p>
			<Field label="Also send a PDF copy to" optional hint="Up to 3 addresses. They receive the PDF only and cannot sign in." error={sendAct.fields.extra_emails}>
				{#snippet children({ id })}<div class="inp"><input {id} bind:value={extraRaw} placeholder="name@company.com, other@company.com" autocomplete="off" /></div>{/snippet}
			</Field>
			{#if extra.good.length || extra.bad.length}<div class="chips-in">{#each extra.good as g (g)}<span>{g}</span>{/each}{#each extra.bad as b (b)}<span class="bad">{b} (not valid)</span>{/each}</div>{/if}
			<Field label="Message" optional count={[message.length, 1000]} error={sendAct.fields.message_text}>{#snippet children({ id })}<div class="inp ta"><textarea {id} bind:value={message} maxlength="1000" rows="3" dir="auto"></textarea></div>{/snippet}</Field>
		</div>
		<footer><button type="button" class="btn btn-o" onclick={() => (sendOpen = false)} disabled={sendAct.busy}>Cancel</button><button type="submit" class="btn btn-p" disabled={sendAct.busy || extra.bad.length > 0}>{sendAct.busy ? 'Sending…' : 'Send invoice'}</button></footer>
	</form>
</Dialog>

<Dialog open={!!conflict} title="This draft changed" onclose={() => (conflict = null)}>
	<div class="body"><p>This draft changed in another tab or by a teammate.</p></div>
	<footer><button type="button" class="btn btn-o" onclick={keepMine}>Keep mine</button><button type="button" class="btn btn-p" onclick={reloadConflict}>Reload</button></footer>
</Dialog>

<Dialog bind:open={confirmLeave} title="Save this draft first?">
	<div class="body"><p>You have changes that are not saved.</p></div>
	<footer>
		<button type="button" class="btn btn-o" onclick={() => (confirmLeave = false)}>Stay</button>
		<button type="button" class="btn btn-o" onclick={() => { dirty = false; history.back(); }}>Leave</button>
		<button type="button" class="btn btn-p" onclick={async () => { if (await save()) { confirmLeave = false; await goto('/invoices'); } else confirmLeave = false; }}>Save</button>
	</footer>
</Dialog>

<style>
	:global(.hide-lg){display:none}
	@media (max-width:1024px){:global(.hide-lg){display:flex}:global(.hide-preview-sm){display:none}}
</style>
