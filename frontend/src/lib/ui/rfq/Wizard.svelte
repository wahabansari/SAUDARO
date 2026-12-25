<script lang="ts">
	import { beforeNavigate, goto } from '$app/navigation';
	import { page } from '$app/state';
	import { onMount, tick } from 'svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import Button from '$lib/ui/Button.svelte';
	import Dialog from './Dialog.svelte';
	import FormField from './FormField.svelte';
	import HsCombo from './HsCombo.svelte';
	import Select from '$lib/ui/Select.svelte';
	import InviteStores from './InviteStores.svelte';
	import { toasts } from '$lib/market/state.svelte';
	import { loadBackup, saveBackup, clearBackup } from '$lib/rfq/backup';
	import { ApiFail, call, describe, upload } from '$lib/rfq/client';
	import { CERTS, COUNTRY_LIST, CURRENCIES, CUSTOM_PAYMENT, HINTS, INCOTERMS, INCOTERM_TAGS, PAYMENT_TERMS, UNITS } from '$lib/rfq/format';
	import type { Draft, Rfq } from '$lib/rfq/types';
	import { ATTACH_MAX, ATTACH_TYPES, FIELD_STEP, STEPS, apiName, changedKeys, draftName, emptyDraft, fromRfq, isoDay, LOCKED_AFTER_QUOTE, toPayload, validateStep } from '$lib/rfq/wizard';
	import Check from 'phosphor-svelte/lib/Check';
	import CircleNotch from 'phosphor-svelte/lib/CircleNotch';
	import FileText from 'phosphor-svelte/lib/FileText';
	import Trash from 'phosphor-svelte/lib/Trash';

	interface Cat { slug: string; name: string; children?: Cat[] }
	let { initial = null, categories, canBilling, prefill = null }: { initial?: Rfq | null; categories: Cat[]; canBilling: boolean; prefill?: { token: string; fields: Partial<Draft> } | null } = $props();

	const published = $derived(initial !== null && initial.status !== 'draft');
	const hasQuotes = $derived(published && (initial?.quote_count ?? 0) > 0);
	let rfq = $state<Rfq | null>(null);
	let d = $state<Draft>(emptyDraft());
	let saved = $state<Draft>(emptyDraft());
	let errors = $state<Record<string, string>>({});
	let banner = $state<string[] | null>(null);
	let notice = $state<string | null>(null);
	let status = $state<'idle' | 'saving' | 'saved' | 'retry'>('idle');
	let sending = $state(false);
	let touched = $state<Record<string, boolean>>({});
	let preview = $state<number | null>(null);
	let previewing = $state(false);
	let invite = $state(false);
	let linkDialog = $state(false);
	let linkOnce = $state<string | null>(null);
	let restore = $state<{ draft: Draft; at: number } | null>(null);
	let heading = $state<HTMLElement>();
	let files = $state<File[]>([]);
	let uploading = $state(false);
	let discard = $state(false);
	let busy = $state<string | null>(null);
	let pendingFiles = $state<Array<{ name: string; percent: number }>>([]);
	let customPay = $state(false);
	const payPick = $derived(PAYMENT_TERMS.includes(d.payment_terms) ? d.payment_terms : customPay || d.payment_terms ? CUSTOM_PAYMENT : '');
	function setPay(v: string) {
		customPay = v === CUSTOM_PAYMENT;
		if (v === CUSTOM_PAYMENT) {
			if (PAYMENT_TERMS.includes(d.payment_terms)) d.payment_terms = '';
		} else d.payment_terms = v;
	}

	const key = $derived(`rfq-wizard:${rfq?.id ?? initial?.id ?? 'new'}`);
	const step = $derived(Math.min(5, Math.max(1, Number(page.url.searchParams.get('step')) || 1)));
	const attachments = $derived(rfq?.attachments ?? []);
	const locked = (field: string) => hasQuotes && LOCKED_AFTER_QUOTE.has(field);
	const dirty = $derived(JSON.stringify(d) !== JSON.stringify(saved));

	// ---- category picker (two levels)
	const parentOf = $derived(categories.find((c) => c.slug === d.category) ?? categories.find((c) => c.children?.some((k) => k.slug === d.category)));
	let parentSlug = $state('');
	$effect(() => {
		if (parentOf && parentOf.slug !== parentSlug) parentSlug = parentOf.slug;
	});
	const subcats = $derived(categories.find((c) => c.slug === parentSlug)?.children ?? []);

	onMount(async () => {
		if (initial) {
			rfq = initial;
			d = fromRfq(initial);
			saved = structuredClone($state.snapshot(d));
		}
		const b = await loadBackup<Draft>(`rfq-wizard:${initial?.id ?? 'new'}`);
		if (b && JSON.stringify(b.value) !== JSON.stringify(d) && b.value.product_name) restore = { draft: b.value, at: b.saved_at };
		else if (!initial) d = { ...d, ...(prefill?.fields ?? {}) };
		void guardStep();
	});
	function useBackup() {
		if (restore) d = { ...emptyDraft(), ...restore.draft };
		restore = null;
	}
	async function dropBackup() {
		restore = null;
		await clearBackup(key);
	}

	/** A person cannot open a step ahead of the first step that is not valid yet. */
	async function guardStep() {
		for (let s = 1; s < step; s++) {
			const e = validateStep(s, d, { hasChildren: needsChild });
			if (Object.keys(e).length) {
				errors = e;
				return void (await go(s));
			}
		}
	}
	const needsChild = $derived(Boolean(parentSlug) && (categories.find((c) => c.slug === parentSlug)?.children?.length ?? 0) > 0 && d.category === parentSlug);

	async function go(n: number, replace = false) {
		const p = new URLSearchParams(page.url.searchParams);
		p.set('step', String(n));
		await goto(`?${p}`, { replaceState: replace, keepFocus: true, noScroll: true });
		await tick();
		heading?.focus();
		window.scrollTo({ top: 0, behavior: 'smooth' });
	}

	// ---- autosave: 2 seconds after the last change, and when moving on
	let saveTimer: ReturnType<typeof setTimeout>;
	let lastJson = '';
	$effect(() => {
		const json = JSON.stringify(d);
		if (json === lastJson) return;
		lastJson = json;
		void saveBackup(key, $state.snapshot(d));
		clearTimeout(saveTimer);
		saveTimer = setTimeout(() => void save(), 2000);
		touchPreview();
	});

	async function save(): Promise<boolean> {
		clearTimeout(saveTimer);
		const before = structuredClone($state.snapshot(d));
		if (!rfq && before.product_name.trim().length < 3) return true; // nothing worth a draft yet
		status = 'saving';
		try {
			if (!rfq) {
				rfq = await call<Rfq>('POST', prefill?.token ? `rfqs?prefill_token=${encodeURIComponent(prefill.token)}` : 'rfqs', toPayload(before));
			} else {
				const keys = changedKeys(saved, before).filter((k) => !(hasQuotes && LOCKED_AFTER_QUOTE.has(k)));
				if (keys.length) rfq = await call<Rfq>('PATCH', `rfqs/${rfq.id}`, toPayload(before, keys));
			}
			saved = before;
			status = 'saved';
			setTimeout(() => status === 'saved' && (status = 'idle'), 2000);
			return true;
		} catch (e) {
			if (e instanceof ApiFail && e.code === 'RFQ_LOCKED_FIELD') {
				notice = describe(e);
				d = { ...saved };
				status = 'idle';
				return false;
			}
			if (e instanceof ApiFail && e.status < 500 && e.status !== 0 && e.status !== 429) {
				applyServerErrors(e);
				status = 'idle';
				return false;
			}
			status = 'retry'; // the form is never lost: try again quietly
			saveTimer = setTimeout(() => void save(), 5000);
			return false;
		}
	}
	function applyServerErrors(e: ApiFail) {
		const mapped: Record<string, string> = {};
		for (const [f, m] of Object.entries(e.fields)) mapped[draftName(f)] = m;
		errors = { ...errors, ...mapped };
		const first = Math.min(...Object.keys(e.fields).map((f) => FIELD_STEP[f] ?? 99));
		if (Number.isFinite(first) && first < 99) void go(first);
	}

	// ---- match preview (600 ms after the last change). Counts only, never names.
	let previewTimer: ReturnType<typeof setTimeout>;
	function touchPreview() {
		clearTimeout(previewTimer);
		previewing = true;
		previewTimer = setTimeout(async () => {
			try {
				const r = await call<{ count: number }>('POST', 'rfqs/match-preview', {
					category: d.category || null, visibility: d.visibility, required_certs: d.required_certs,
					supplier_country: d.supplier_country || null, min_supplier_years: d.min_supplier_years ? Number(d.min_supplier_years) : null,
					invited_count: d.invite_slugs.length
				});
				preview = r.count;
			} catch {
				preview = null;
			} finally {
				previewing = false;
			}
		}, 600);
	}
	const matchText = $derived(
		previewing ? 'Looking...' : preview === null ? 'Not available right now' : d.visibility === 'private_link' ? 'Only people with your link can see this RFQ' : preview < 3 ? 'Not enough matching stores yet. You can still post' : `About ${preview} matching ${d.visibility === 'invited' ? 'invited' : 'verified'} stores will be notified`
	);

	// ---- steps
	function check(n: number): boolean {
		const e = validateStep(n, d, { hasChildren: needsChild });
		errors = { ...Object.fromEntries(Object.entries(errors).filter(([k]) => (FIELD_STEP[apiName(k)] ?? 0) !== n)), ...e };
		if (Object.keys(e).length) {
			void tick().then(() => document.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus());
			banner = Object.values(e);
			return false;
		}
		banner = null;
		return true;
	}
	async function next() {
		if (busy || !check(step)) return;
		busy = `Saving step ${step} of 5…`;
		try {
			await save();
			if (step < 5) await go(step + 1);
		} finally {
			busy = null;
		}
	}
	function blur(field: string) {
		touched[field] = true;
	}
	const err = (field: string) => errors[field] ?? null;

	// ---- files
	async function ensureDraft(): Promise<boolean> {
		if (rfq) return true;
		if (d.product_name.trim().length < 3) {
			errors = { ...errors, product_name: 'Add a product name before attaching files.' };
			return false;
		}
		return save();
	}
	async function addFiles(list: FileList | null) {
		if (!list?.length || !(await ensureDraft()) || !rfq) return;
		uploading = true;
		notice = null;
		for (const f of Array.from(list)) {
			if (!ATTACH_TYPES.includes(f.type)) { notice = `${f.name}: only PDF, JPG, PNG and XLSX files are allowed.`; continue; }
			if (f.size > ATTACH_MAX) { notice = `${f.name}: files can be 20 MB at most.`; continue; }
			if (attachments.length >= 8) { notice = 'An RFQ can have 8 files at most.'; break; }
			const row = { name: f.name, percent: 0 };
			pendingFiles = [...pendingFiles, row];
			try {
				rfq = await upload<Rfq>(`rfqs/${rfq.id}/attachments`, f, {}, { onProgress: (n) => (pendingFiles = pendingFiles.map((r) => (r.name === row.name ? { ...r, percent: n } : r))) });
			} catch (e) {
				notice = `${f.name}: ${describe(e)}`;
			} finally {
				pendingFiles = pendingFiles.filter((r) => r.name !== row.name);
			}
		}
		uploading = false;
	}
	async function removeFile(id: string) {
		if (!rfq) return;
		try {
			await call('DELETE', `rfqs/${rfq.id}/attachments/${id}`);
			rfq = { ...rfq, attachments: rfq.attachments.filter((a) => a.id !== id) };
		} catch (e) {
			notice = describe(e);
		}
	}

	// ---- publish, save changes, discard
	async function publish() {
		if (sending) return;
		for (let s = 1; s <= 5; s++) {
			if (!check(s)) return void (await go(s));
		}
		sending = true;
		banner = null;
		try {
			if (!(await save()) || !rfq) throw new Error('save');
			if (d.visibility === 'invited' && d.invite_slugs.length) await call('POST', `rfqs/${rfq.id}/invites`, { store_slugs: d.invite_slugs });
			const out = await call<Rfq>('POST', `rfqs/${rfq.id}/publish`);
			await clearBackup(key);
			saved = structuredClone($state.snapshot(d));
			if (out.private_link) {
				linkOnce = `${location.origin}/rfq/join/${out.private_link}`;
				linkDialog = true;
				rfq = out;
			} else {
				toasts.push('RFQ posted');
				await goto(`/rfqs/${out.id}`);
			}
		} catch (e) {
			if (e instanceof ApiFail) {
				if (e.code === 'RFQ_INCOMPLETE' || Object.keys(e.fields).length) {
					banner = Object.values(e.fields).length ? Object.values(e.fields) : [describe(e)];
					applyServerErrors(e);
				} else banner = [describe(e)];
			} else if (!(e instanceof Error && e.message === 'save')) banner = ['Something went wrong. Please try again.'];
		} finally {
			sending = false;
		}
	}
	async function saveChanges() {
		if (sending) return;
		for (let s = 1; s <= 5; s++) if (!check(s)) return void (await go(s));
		sending = true;
		if (await save()) {
			await clearBackup(key);
			saved = structuredClone($state.snapshot(d));
			toasts.push('Changes saved');
			await goto(`/rfqs/${rfq!.id}`);
		}
		sending = false;
	}
	async function saveDraftAndLeave() {
		if (await save()) {
			saved = structuredClone($state.snapshot(d));
			toasts.push('Draft saved');
			await goto('/rfqs');
		}
	}
	async function discardDraft() {
		sending = true;
		try {
			if (rfq) await call('POST', `rfqs/${rfq.id}/cancel`);
			await clearBackup(key);
			saved = structuredClone($state.snapshot(d));
			await goto('/rfqs');
		} catch (e) {
			notice = describe(e);
			discard = false;
		} finally {
			sending = false;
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
	async function finishLink() {
		linkDialog = false;
		linkOnce = null;
		await goto(`/rfqs/${rfq?.id}`);
	}

	// Warn before leaving with changes that are not saved.
	beforeNavigate((nav) => {
		if (!dirty || linkDialog || nav.willUnload === false && nav.to?.url.pathname === page.url.pathname) return;
		if (nav.to?.url.pathname === page.url.pathname) return;
		if (!confirm('You have changes that are not saved yet. Leave anyway?')) nav.cancel();
	});
	function unload(e: BeforeUnloadEvent) {
		if (dirty) e.preventDefault();
	}
	const tomorrow = isoDay(1);
	const certsOn = (c: string) => d.required_certs.includes(c);
	const toggleCert = (c: string) => (d.required_certs = certsOn(c) ? d.required_certs.filter((x) => x !== c) : [...d.required_certs, c]);
	const summaryLines = $derived([
		['Product', d.product_name || 'Not set'], ['Quantity', d.quantity ? `${d.quantity} ${d.unit}` : 'Not set'],
		['Incoterm', d.incoterm || 'Not set'], ['Destination', d.dest_country ? `${COUNTRY_LIST.find((c) => c.code === d.dest_country)?.name ?? d.dest_country}` : 'Not set'],
		['Deadline', d.quotes_due || 'Not set']
	]);
</script>

<svelte:window onbeforeunload={unload} />

<p class="rq-progress" aria-hidden="true"><i style="width:{(step / 5) * 100}%"></i></p>
<ol class="rq-steps" aria-label="Steps">
	{#each STEPS as label, i (label)}
		{@const n = i + 1}
		<li class:on={step === n} class:done={step > n} aria-current={step === n ? 'step' : undefined}>
			<button type="button" disabled={n > step} onclick={() => go(n)}><i>{#if step > n}<Check size={14} weight="bold" aria-label="Done" />{:else}{n}{/if}</i><span class="rq-hide-md">{label}</span></button>
			{#if n < 5}<span class="ln"></span>{/if}
		</li>
	{/each}
</ol>

{#if restore}
	<div class="rq-banner info" style="margin-bottom:16px" role="status">
		<b>Continue where you left off?</b> We kept a copy of your form from {new Date(restore.at).toLocaleString()}.
		<span class="row g8" style="margin-top:8px"><Button size="sm" onclick={useBackup}>Continue</Button><Button size="sm" variant="outline" onclick={dropBackup}>Start over</Button></span>
	</div>
{/if}
{#if hasQuotes}<div class="rq-banner warn" style="margin-bottom:16px">Stores have quoted. Only the specifications, the deadline and the delivery date can change. Other fields are locked.</div>{/if}
{#if notice}<div style="margin-bottom:16px"><Alert variant="error">{notice}</Alert></div>{/if}
{#if banner?.length}
	<div class="rq-errsum" role="alert"><b>Complete these items to continue</b><ul>{#each [...new Set(banner)] as m (m)}<li>{m}</li>{/each}</ul></div>
{/if}

<div class="rq-wiz" style="margin-top:16px">
	<form class="card pad24" onsubmit={(e) => { e.preventDefault(); void (step < 5 ? next() : published ? saveChanges() : publish()); }} novalidate>
		<div class="rq-step rq-in" data-step={step}>
			<h2 bind:this={heading} tabindex="-1">Step {step} of 5: {STEPS[step - 1]}</h2>

			{#if step === 1}
				<FormField label="Product title" error={err('product_name')} count={[d.product_name.length, 140]}>
					{#snippet children({ id, describedby, invalid })}
						<div class="inp" class:bad={invalid}><input {id} bind:value={d.product_name} maxlength="150" disabled={locked('product_name')} aria-describedby={describedby} aria-invalid={invalid} onblur={() => blur('product_name')} placeholder="Example: Basmati rice 1121, 5% broken" /></div>
					{/snippet}
				</FormField>
				<div class="rq-two">
					<FormField label="Category" error={err('category')} hint={hasQuotes ? 'Locked because stores have quoted' : undefined}>
						{#snippet children({ id, describedby, invalid })}
							<div class="inp sel" class:bad={invalid}><select {id} bind:value={parentSlug} disabled={locked('category')} aria-describedby={describedby} aria-invalid={invalid} onchange={() => { d.category = categories.find((c) => c.slug === parentSlug)?.children?.length ? '' : parentSlug; }}>
								<option value="">Choose a category</option>
								{#each categories as c (c.slug)}<option value={c.slug}>{c.name}</option>{/each}
							</select></div>
						{/snippet}
					</FormField>
					{#if subcats.length}
						<FormField label="Type" error={needsChild || !d.category ? err('category') : null}>
							{#snippet children({ id })}
								<div class="inp sel"><select {id} bind:value={d.category} disabled={locked('category')}><option value="">Choose a type</option>{#each subcats as c (c.slug)}<option value={c.slug}>{c.name}</option>{/each}</select></div>
							{/snippet}
						</FormField>
					{/if}
				</div>
				<FormField label="HS code" optional error={err('hs_code')} help={HINTS.hs_code}>
					{#snippet children({ id, describedby, invalid })}
						<HsCombo {id} bind:value={d.hs_code} seed={d.product_name} disabled={locked('hs_code')} {invalid} {describedby} />
					{/snippet}
				</FormField>
				<FormField label="Description and specifications" error={err('specs')} count={[d.specs.length, 3000]}>
					{#snippet children({ id, describedby, invalid })}
						<div class="inp ta" class:bad={invalid}><textarea {id} rows="5" bind:value={d.specs} maxlength="3100" aria-describedby={describedby} aria-invalid={invalid} placeholder="Grade, size, moisture, packing, quality standard, anything a store needs to price this."></textarea></div>
					{/snippet}
				</FormField>
				<div class="fld">
					<span class="lbl">Attachments <em>(optional)</em></span>
					<label class="rq-drop">
						<input type="file" multiple hidden accept=".pdf,.jpg,.jpeg,.png,.xlsx" onchange={(e) => { void addFiles(e.currentTarget.files); e.currentTarget.value = ''; }} />
						{uploading ? 'Uploading...' : 'Choose files: PDF, JPG, PNG or XLSX, up to 8 files of 20 MB'}
					</label>
					{#if attachments.length || pendingFiles.length}
						<ul class="rq-files">
								{#each pendingFiles as p (p.name)}<li class="up"><FileText size={18} weight="duotone" aria-hidden="true" /><span class="name">{p.name}</span><span class="muted xs">{p.percent >= 100 ? 'Processing…' : `${p.percent}%`}</span><span class="bar"><i style="width:{p.percent}%"></i></span></li>{/each}
							{#each attachments as a (a.id)}
								<li><FileText size={18} weight="duotone" aria-hidden="true" /><span class="name">{a.name ?? 'File'}</span><span class="muted xs">{Math.max(1, Math.round(a.size_bytes / 1024))} KB</span><button type="button" class="ibtn" aria-label="Remove {a.name ?? 'file'}" onclick={() => removeFile(a.id)}><Trash size={15} aria-hidden="true" weight="duotone" /></button></li>
							{/each}
						</ul>
					{/if}
				</div>
				{:else if step === 2}
					<div class="rq-two">
						<FormField label="Quantity" error={err('quantity')}>
							{#snippet children({ id, describedby, invalid })}
								<div class="inp" class:bad={invalid}><input {id} inputmode="decimal" bind:value={d.quantity} disabled={locked('quantity')} aria-describedby={describedby} aria-invalid={invalid} autocomplete="off" placeholder="e.g. 500" /><span class="addon"><Select bare label="Unit" size="sm" width="104px" align="end" bind:value={d.unit} options={UNITS.map((u) => [u, u])} disabled={locked('unit')} /></span></div>
							{/snippet}
						</FormField>
						<FormField label="Target price per unit" optional error={err('target_price')}>
							{#snippet children({ id, describedby, invalid })}
								<div class="inp" class:bad={invalid}><span class="addon lead"><Select bare label="Currency" size="sm" width="84px" bind:value={d.target_currency} options={CURRENCIES.map((c) => [c, c])} disabled={locked('target_currency')} /></span><input {id} inputmode="decimal" bind:value={d.target_price} disabled={locked('target_price')} aria-describedby={describedby} aria-invalid={invalid} autocomplete="off" placeholder="0.00" /><span class="sfx">/ {d.unit}</span></div>
							{/snippet}
						</FormField>
					</div>
					<fieldset class="fld-gap" style="border:0;padding:0;margin:0"><legend class="lbl">Price visibility</legend>
						<div class="rq-opts">
							<label class="chk rd"><input type="radio" name="vis" checked={!d.target_visible} onchange={() => (d.target_visible = false)} disabled={locked('target_visible')} /><span class="bx" aria-hidden="true"></span>Hidden: only you see the target price</label>
							<label class="chk rd"><input type="radio" name="vis" checked={d.target_visible} onchange={() => (d.target_visible = true)} disabled={locked('target_visible')} /><span class="bx" aria-hidden="true"></span>Visible to stores on the board</label>
						</div>
					</fieldset>
					<div class="rq-two">
						<FormField label="Deadline for quotes" error={err('quotes_due')|| err('quotes_due_at')} hint="Between tomorrow and 60 days from now.">
							{#snippet children({ id, describedby, invalid })}
								<div class="inp" class:bad={invalid}><input {id} type="date" bind:value={d.quotes_due} min={tomorrow} max={isoDay(60)} aria-describedby={describedby} aria-invalid={invalid} /></div>
							{/snippet}
						</FormField>
						<FormField label="Needed by" error={err('delivery_by')} hint="After the quotation deadline, within 1 year.">
							{#snippet children({ id, describedby, invalid })}
								<div class="inp" class:bad={invalid}><input {id} type="date" bind:value={d.delivery_by} min={d.quotes_due || tomorrow} max={isoDay(365)} aria-describedby={describedby} aria-invalid={invalid} /></div>
							{/snippet}
						</FormField>
					</div>
					<FormField label="Samples" optional>
						{#snippet children({ id })}
							<div class="inp sel"><select {id} bind:value={d.sample_pref} disabled={locked('sample_pref')}><option value="none">Not needed</option><option value="free">Free samples preferred</option><option value="paid_ok">Paid samples are fine</option></select></div>
						{/snippet}
					</FormField>
			{:else if step === 3}
				<div class="rq-two">
					<FormField label="Destination country" error={err('dest_country')}>
						{#snippet children({ id, describedby, invalid })}
							<div class="inp sel" class:bad={invalid}><select {id} bind:value={d.dest_country} disabled={locked('dest_country')} aria-describedby={describedby} aria-invalid={invalid}><option value="">Choose a country</option>{#each COUNTRY_LIST as c (c.code)}<option value={c.code}>{c.name}</option>{/each}</select></div>
						{/snippet}
					</FormField>
					<FormField label="Destination port or city" error={err('dest_port')}>
						{#snippet children({ id, describedby, invalid })}
							<div class="inp" class:bad={invalid}><input {id} bind:value={d.dest_port} maxlength="90" disabled={locked('dest_port')} aria-describedby={describedby} aria-invalid={invalid} placeholder="Jebel Ali" /></div>
						{/snippet}
					</FormField>
				</div>
				<div class="rq-two">
					<FormField label="Incoterm" error={err('incoterm')} help={d.incoterm ? HINTS[d.incoterm] : 'An Incoterm says who pays for freight, insurance and customs. Choose one to see what it means.'}>
						{#snippet children({ id, describedby, invalid })}
							<div class="inp sel" class:bad={invalid}><select {id} bind:value={d.incoterm} disabled={locked('incoterm')} aria-describedby={describedby} aria-invalid={invalid}><option value="">Choose an Incoterm</option>{#each INCOTERMS as t (t)}<option value={t}>{t} · {INCOTERM_TAGS[t]}</option>{/each}</select></div>
						{/snippet}
					</FormField>
					<FormField label="Payment terms" error={err('payment_terms')} help={HINTS.payment}>
						{#snippet children({ id, describedby, invalid })}
							<div class="inp sel" class:bad={invalid}><select {id} value={payPick} onchange={(e) => setPay(e.currentTarget.value)} disabled={locked('payment_terms')} aria-describedby={describedby} aria-invalid={invalid}><option value="">Choose payment terms</option>{#each PAYMENT_TERMS as p (p)}<option value={p}>{p}</option>{/each}<option value={CUSTOM_PAYMENT}>Custom terms…</option></select></div>
						{/snippet}
					</FormField>
				</div>
				{#if payPick === CUSTOM_PAYMENT}
					<FormField label="Your payment terms" error={err('payment_terms')}>
						{#snippet children({ id, describedby, invalid })}
							<div class="inp" class:bad={invalid}><input {id} bind:value={d.payment_terms} maxlength="200" disabled={locked('payment_terms')} aria-describedby={describedby} aria-invalid={invalid} placeholder="Describe how and when you will pay" /></div>
						{/snippet}
					</FormField>
				{/if}
				<FormField label="Packaging notes" optional error={err('packaging')} hint="Separate items with commas, up to 10." count={[d.packaging.length, 500]}>
					{#snippet children({ id, describedby, invalid })}
						<div class="inp ta" class:bad={invalid}><textarea {id} rows="3" bind:value={d.packaging} maxlength="520" disabled={locked('packaging')} aria-describedby={describedby} aria-invalid={invalid}></textarea></div>
					{/snippet}
				</FormField>
			{:else if step === 4}
				<fieldset class="col g10" style="border:0;padding:0;margin:0"><legend class="lbl">Who can see this RFQ</legend>
					{#each [['verified', 'Verified stores', 'Shown on the public board and sent to matching verified stores.'], ['invited', 'Invite stores', 'Only the stores you choose can see it.'], ['private_link', 'Private link', 'Not listed anywhere. Share the link with the stores you pick.']] as [v, t, s] (v)}
						<label class="opt" class:on={d.visibility === v}><input type="radio" name="visibility" value={v} bind:group={d.visibility} disabled={locked('visibility')} class="sr-only" /><span><b>{t}</b><small>{s}</small></span></label>
					{/each}
				</fieldset>
				{#if d.visibility === 'invited'}
					<div class="fld">
						<span class="lbl">Invited stores ({d.invite_slugs.length}/50)</span>
						<div class="row g8" style="flex-wrap:wrap">{#each d.invite_slugs as s (s)}<span class="tag b">{s}</span>{/each}<button type="button" class="btn btn-o btn-sm" onclick={() => (invite = true)}>{d.invite_slugs.length ? 'Change stores' : 'Choose stores'}</button></div>
						{#if err('invites')}<p class="err">{err('invites')}</p>{/if}
					</div>
				{/if}
				<fieldset class="col g8" style="border:0;padding:0;margin:0"><legend class="lbl">Required certificates <em>(optional)</em></legend>
					<div class="row g12" style="flex-wrap:wrap">{#each CERTS as [c, label] (c)}<label class="chk"><input type="checkbox" checked={certsOn(c)} onchange={() => toggleCert(c)} disabled={locked('required_certs')} /><span class="bx" aria-hidden="true"></span>{label}</label>{/each}</div>
				</fieldset>
				<div class="rq-two">
					<FormField label="Supplier country" optional>
						{#snippet children({ id })}
							<div class="inp sel"><select {id} bind:value={d.supplier_country} disabled={locked('supplier_country')}><option value="">Any country</option>{#each COUNTRY_LIST as c (c.code)}<option value={c.code}>{c.name}</option>{/each}</select></div>
						{/snippet}
					</FormField>
					<FormField label="Minimum supplier history" optional>
						{#snippet children({ id })}
							<div class="inp sel"><select {id} bind:value={d.min_supplier_years} disabled={locked('min_supplier_years')}><option value="">Any</option><option value="1">1 year</option><option value="3">3 years</option><option value="5">5 years</option></select></div>
						{/snippet}
					</FormField>
				</div>
			{:else}
				<p class="muted sm">Used when invoices start. These details are saved with the RFQ and are never shown to stores.</p>
				{#if !canBilling}<Alert variant="info">Only an owner or admin can save billing details.</Alert>{/if}
				<div class="rq-two">
				<FormField label="Billing name" optional error={err('billing_name')}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={d.billing_name} maxlength="140" disabled={!canBilling || locked('billing_name')} autocomplete="organization" /></div>{/snippet}</FormField>
				<FormField label="Tax number" optional error={err('tax_no')} hint={rfq?.tax_no_set ? 'A tax number is saved. Leave empty to keep it.' : undefined}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={d.tax_no} maxlength="64" disabled={!canBilling || locked('tax_no')} autocomplete="off" /></div>{/snippet}</FormField>
				</div>
				<FormField label="Billing address" optional error={err('billing_address')} count={[d.billing_address.length, 400]}>{#snippet children({ id })}<div class="inp ta"><textarea {id} rows="3" bind:value={d.billing_address} maxlength="420" disabled={!canBilling || locked('billing_address')} autocomplete="street-address"></textarea></div>{/snippet}</FormField>
				<FormField label="Invoice currency" optional>{#snippet children({ id })}<div class="inp sel"><select {id} bind:value={d.invoice_currency} disabled={!canBilling || locked('invoice_currency')}>{#each CURRENCIES as c (c)}<option>{c}</option>{/each}</select></div>{/snippet}</FormField>
			{/if}

				<div class="rq-actions">
					<span class="row g12">
						{#if step > 1}<Button variant="outline" onclick={() => go(step - 1)}>Back</Button>{/if}
						<span class="rq-saved" class:ok={status === 'saved'} role="status">
							{#if status === 'saving'}<CircleNotch size={14} aria-hidden="true" weight="duotone" /> Saving...{:else if status === 'saved'}<Check size={14} weight="bold" aria-hidden="true" /> Saved{:else if status === 'retry'}Not saved. Retrying...{/if}
						</span>
					</span>
					<span class="grp">
						{#if !published}
							{#if rfq}<Button variant="text" onclick={() => (discard = true)}>Discard draft</Button>{/if}
							<Button variant="ghost" onclick={saveDraftAndLeave}>Save as draft</Button>
						{/if}
						{#if step < 5}<Button type="submit">Next</Button>
						{:else if published}<Button type="submit" loading={sending}>Save changes</Button>
						{:else}<Button type="submit" loading={sending}>Post RFQ</Button>{/if}
					</span>
				</div>
		</div>
	</form>

	<aside class="rq-sum" aria-label="Summary">
		<div class="card pad24">
			<h3>Summary</h3>
			<div class="col g8" style="margin-top:12px">{#each summaryLines as [k, v] (k)}<div class="rq-sumline"><span class="muted">{k}</span><b style="text-align:right;overflow-wrap:anywhere">{v}</b></div>{/each}</div>
		</div>
		<div class="card pad24 rq-match" aria-live="polite"><span class="muted xs">Who will see it</span><b>{preview !== null && !previewing && d.visibility !== 'private_link' ? preview : ''}</b>{matchText}</div>
	</aside>
</div>

<div class="rq-sticky"><span class="grow">{matchText}</span>{#if step < 5}<Button size="sm" onclick={next}>Next</Button>{:else}<Button size="sm" loading={sending} onclick={() => (published ? saveChanges() : publish())}>{published ? 'Save' : 'Post RFQ'}</Button>{/if}</div>

{#if busy || sending}
	<div class="rq-busy" role="alertdialog" aria-live="assertive" aria-label="Please wait"><div><CircleNotch class="rq-spin" size={34} weight="bold" aria-hidden="true" />{busy ?? 'Posting your RFQ…'}<small>Please do not close this page</small></div></div>
{/if}

<InviteStores bind:open={invite} bind:selected={d.invite_slugs} />

<Dialog bind:open={linkDialog} title="Your private link" busy>
	<div class="body">
		<p>Share this link with the stores you choose. Anyone with it can read the RFQ and quote.</p>
		{#if linkOnce}<p class="rq-link">{linkOnce}</p>{/if}
		<Alert variant="warning">This link is shown only now. If you lose it, you can make a new one from the RFQ page.</Alert>
	</div>
	<footer><Button variant="outline" onclick={() => linkOnce && copy(linkOnce)}>Copy link</Button><Button onclick={finishLink}>Done</Button></footer>
</Dialog>

<Dialog bind:open={discard} title="Discard this draft?" busy={sending}>
	<div class="body"><p>The draft and its files are removed. This cannot be undone.</p></div>
	<footer><Button variant="outline" onclick={() => (discard = false)} disabled={sending}>Keep draft</Button><Button loading={sending} onclick={discardDraft}>Discard</Button></footer>
</Dialog>
