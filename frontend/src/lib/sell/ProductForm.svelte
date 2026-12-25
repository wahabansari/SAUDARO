<script lang="ts">
	import { goto, invalidateAll } from '$app/navigation';
	import FormField from '$lib/ui/rfq/FormField.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import Switch from '$lib/ui/Switch.svelte';
	import Button from '$lib/ui/Button.svelte';
	import { ApiFail, call, describe, upload, type FieldErrors } from '$lib/rfq/client';
	import { CERTS, COUNTRY_LIST, CURRENCIES, INCOTERMS, UNITS } from '$lib/rfq/format';
	import { toasts } from '$lib/market/state.svelte';
	import { DOC_KINDS, type ProductSelf } from './types';
	import type { CategoryNode } from '$lib/market/types';

	let { product, categories, role }: { product: ProductSelf | null; categories: CategoryNode[]; role: string | null } = $props();
	const canEdit = ['owner', 'admin', 'sales'].includes(role ?? '');
	const flat = (nodes: CategoryNode[], depth = 0): Array<{ slug: string; name: string }> =>
		nodes.flatMap((n) => [{ slug: n.slug, name: `${'– '.repeat(depth)}${n.name}` }, ...flat(n.children ?? [], depth + 1)]);
	const cats = flat(categories);

	let p = $state<ProductSelf | null>(product);
	let title = $state(product?.title ?? '');
	let category = $state(product?.category_slug ?? '');
	let summary = $state(product?.summary ?? '');
	let description = $state(product?.description ?? '');
	let moq = $state(product?.moq?.qty ? String(Number(product.moq.qty)) : '');
	let moqUnit = $state(product?.moq?.unit ?? 'MT');
	let currency = $state(product?.price.currency ?? 'USD');
	let pmin = $state(product?.price.min ?? '');
	let pmax = $state(product?.price.max ?? '');
	let negotiable = $state(product?.price.negotiable ?? true);
	let onRequest = $state(product?.price.on_request ?? false);
	let incoterms = $state<string[]>(product?.incoterms ?? []);
	let port = $state(product?.loading_port ?? '');
	let hs = $state(product?.hs_code ?? '');
	let leadMin = $state(product?.lead_time_days?.[0] != null ? String(product.lead_time_days[0]) : '');
	let leadMax = $state(product?.lead_time_days?.[1] != null ? String(product.lead_time_days[1]) : '');
	let packing = $state(product?.packing ?? '');
	let origin = $state(product?.origin_country ?? '');
	let samples = $state(product?.samples_available ?? false);
	let lc = $state(product?.accepts_lc ?? false);
	let certs = $state<string[]>(product?.certification_codes ?? []);
	let tiers = $state<Array<{ min_qty: string; max_qty: string; unit_price: string }>>(
		(product?.tiers ?? []).map((t) => ({ min_qty: String(t.min_qty), max_qty: t.max_qty == null ? '' : String(t.max_qty), unit_price: t.unit_price }))
	);
	let specs = $state<Array<{ label: string; value: string }>>((product?.specs ?? []).map((s) => ({ ...s })));
	let busy = $state(false);
	let errors = $state<FieldErrors>({});
	let banner = $state<string | null>(null);
	let docKind = $state('certificate');
	let docAccess = $state('verified_importers');

	const toggle = (list: string[], v: string) => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);
	const num = (v: string) => (v.trim() === '' ? null : Number(v));

	function body() {
		const b: Record<string, unknown> = {
			title: title.trim(), summary: summary.trim(), description: description.trim(), incoterms, certification_codes: certs,
			loading_port: port.trim(), packing_text: packing.trim(), price_currency: currency, price_negotiable: negotiable, price_on_request: onRequest,
			samples_available: samples, accepts_lc: lc
		};
		if (category) b.category_slug = category;
		if (moq.trim()) { b.moq_qty = Number(moq); b.moq_unit = moqUnit; }
		if (!onRequest) { if (pmin.trim()) b.price_min = pmin.trim(); if (pmax.trim()) b.price_max = pmax.trim(); }
		if (hs.trim()) b.hs_code = hs.trim();
		if (num(leadMin) != null) b.lead_time_min_days = num(leadMin);
		if (num(leadMax) != null) b.lead_time_max_days = num(leadMax);
		if (origin) b.origin_country = origin;
		return b;
	}
	const cleanTiers = () => tiers.filter((t) => t.min_qty && t.unit_price).map((t) => ({ min_qty: Number(t.min_qty), max_qty: t.max_qty ? Number(t.max_qty) : null, unit_price: t.unit_price }));
	const cleanSpecs = () => specs.filter((s) => s.label.trim() && s.value.trim()).map((s) => ({ label: s.label.trim(), value: s.value.trim() }));

	async function save() {
		if (busy || !canEdit) return;
		errors = {};
		banner = null;
		if (title.trim().length < 5) return void (errors = { title: 'Give the product a title of at least 5 characters.' });
		busy = true;
		try {
			if (p) {
				p = await call<ProductSelf>('PATCH', `store/products/${p.id}`, body());
				p = await call<ProductSelf>('PUT', `store/products/${p.id}/tiers`, { tiers: cleanTiers() });
				p = await call<ProductSelf>('PUT', `store/products/${p.id}/specs`, { specs: cleanSpecs() });
				toasts.push('Product saved');
				await invalidateAll();
			} else {
				const made = await call<ProductSelf>('POST', 'store/products', { ...body(), tiers: cleanTiers(), specs: cleanSpecs() });
				toasts.push('Product created. Add pictures next.');
				await goto(`/sell/products/${made.id}`);
			}
		} catch (e) {
			if (e instanceof ApiFail) errors = e.fields;
			banner = describe(e);
			window.scrollTo({ top: 0, behavior: 'smooth' });
		} finally {
			busy = false;
		}
	}
	async function media(fn: () => Promise<ProductSelf>, ok: string) {
		busy = true;
		try {
			p = await fn();
			toasts.push(ok);
		} catch (e) {
			toasts.push(describe(e));
		} finally {
			busy = false;
		}
	}
	function addImage(e: Event & { currentTarget: HTMLInputElement }) {
		const f = e.currentTarget.files?.[0];
		e.currentTarget.value = '';
		if (f && p) void media(() => upload<ProductSelf>(`store/products/${p!.id}/images`, f), 'Picture added');
	}
	function addDoc(e: Event & { currentTarget: HTMLInputElement }) {
		const f = e.currentTarget.files?.[0];
		e.currentTarget.value = '';
		if (f && p) void media(() => upload<ProductSelf>(`store/products/${p!.id}/documents`, f, { kind: docKind, access: docAccess }), 'Document added');
	}
	function move(i: number, d: number) {
		if (!p) return;
		const ids = p.images.map((x) => x.id);
		const j = i + d;
		if (j < 0 || j >= ids.length) return;
		[ids[i], ids[j]] = [ids[j], ids[i]];
		void media(() => call<ProductSelf>('PUT', `store/products/${p!.id}/images/order`, { ids }), 'Order saved');
	}
	async function publish(on: boolean) {
		if (!p) return;
		busy = true;
		banner = null;
		try {
			p = await call<ProductSelf>('POST', `store/products/${p.id}/${on ? 'publish' : 'unpublish'}`);
			toasts.push(on ? 'Product published' : 'Product hidden');
		} catch (e) {
			banner = e instanceof ApiFail && Array.isArray(e.extra.missing) ? `${describe(e)} Missing: ${(e.extra.missing as string[]).join(', ')}.` : describe(e);
			window.scrollTo({ top: 0, behavior: 'smooth' });
		} finally {
			busy = false;
		}
	}
</script>

<form class="col" style="gap:20px;max-width:820px" onsubmit={(e) => { e.preventDefault(); void save(); }} novalidate>
	<div class="row g8" style="justify-content:space-between;flex-wrap:wrap">
		<div><a href="/sell/products" class="muted sm">← Products</a><h2 style="margin:4px 0 0">{p ? p.title : 'New product'}</h2></div>
		{#if p}<span class="chip {p.status === 'published' ? 'ok' : ''}">{p.status}</span>{/if}
	</div>
	{#if banner}<Alert variant="error">{banner}</Alert>{/if}
	{#if !canEdit}<Alert variant="info">You can view this product but not change it.</Alert>{/if}

	<fieldset class="card ac-card" disabled={!canEdit}>
		<h2>Basics</h2>
		<FormField label="Title" error={errors.title}>{#snippet children({ id, invalid })}<div class="inp" class:bad={invalid}><input {id} bind:value={title} maxlength="140" /></div>{/snippet}</FormField>
		<FormField label="Category" error={errors.category_slug}>{#snippet children({ id })}<div class="inp sel"><select {id} bind:value={category}><option value="">Choose a category</option>{#each cats as c (c.slug)}<option value={c.slug}>{c.name}</option>{/each}</select></div>{/snippet}</FormField>
		<FormField label="Short summary" optional error={errors.summary}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={summary} maxlength="300" /></div>{/snippet}</FormField>
		<FormField label="Description" optional error={errors.description}>{#snippet children({ id })}<div class="inp ta"><textarea {id} rows="6" bind:value={description} maxlength="5000"></textarea></div>{/snippet}</FormField>
		<div class="rq-two">
			<FormField label="Country of origin" optional>{#snippet children({ id })}<div class="inp sel"><select {id} bind:value={origin}><option value="">Not set</option>{#each COUNTRY_LIST as k (k.code)}<option value={k.code}>{k.name}</option>{/each}</select></div>{/snippet}</FormField>
			<FormField label="HS code" optional error={errors.hs_code}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={hs} placeholder="1006.30" maxlength="12" /></div>{/snippet}</FormField>
		</div>
	</fieldset>

	<fieldset class="card ac-card" disabled={!canEdit}>
		<h2>Price and order size</h2>
		<label class="row g8"><Switch bind:checked={onRequest} label="Price on request" /> Price on request</label>
		{#if !onRequest}
			<div class="rq-two">
				<FormField label="Currency">{#snippet children({ id })}<div class="inp sel"><select {id} bind:value={currency}>{#each CURRENCIES as c (c)}<option>{c}</option>{/each}</select></div>{/snippet}</FormField>
				<span></span>
				<FormField label="Lowest price per unit" optional error={errors.price_min}>{#snippet children({ id })}<div class="inp"><input {id} inputmode="decimal" bind:value={pmin} /></div>{/snippet}</FormField>
				<FormField label="Highest price per unit" optional error={errors.price_max}>{#snippet children({ id })}<div class="inp"><input {id} inputmode="decimal" bind:value={pmax} /></div>{/snippet}</FormField>
			</div>
			<label class="row g8"><Switch bind:checked={negotiable} label="Price is negotiable" /> Price is negotiable</label>
		{/if}
		<div class="rq-two">
			<FormField label="Minimum order" optional error={errors.moq_qty}>{#snippet children({ id })}<div class="inp"><input {id} inputmode="decimal" bind:value={moq} /></div>{/snippet}</FormField>
			<FormField label="Unit">{#snippet children({ id })}<div class="inp sel"><select {id} bind:value={moqUnit}>{#each UNITS as u (u)}<option>{u}</option>{/each}</select></div>{/snippet}</FormField>
		</div>
		<h3>Price tiers <span class="muted sm">(optional)</span></h3>
		{#each tiers as t, i (i)}
			<div class="row g8" style="align-items:end;flex-wrap:wrap">
				<div class="inp" style="width:110px"><input aria-label="From quantity" placeholder="From" inputmode="numeric" bind:value={t.min_qty} /></div>
				<div class="inp" style="width:110px"><input aria-label="To quantity" placeholder="To (open)" inputmode="numeric" bind:value={t.max_qty} /></div>
				<div class="inp" style="width:130px"><input aria-label="Unit price" placeholder="Unit price" inputmode="decimal" bind:value={t.unit_price} /></div>
				<button type="button" class="btn btn-t sm" onclick={() => (tiers = tiers.filter((_, k) => k !== i))}>Remove</button>
			</div>
		{/each}
		{#if tiers.length < 10}<div><button type="button" class="btn btn-o sm" onclick={() => (tiers = [...tiers, { min_qty: '', max_qty: '', unit_price: '' }])}>Add tier</button></div>{/if}
	</fieldset>

	<fieldset class="card ac-card" disabled={!canEdit}>
		<h2>Shipping and terms</h2>
		<fieldset class="fld"><legend>Incoterms you offer</legend><div class="chips">{#each INCOTERMS as t (t)}<button type="button" class="chip" class:on={incoterms.includes(t)} aria-pressed={incoterms.includes(t)} onclick={() => (incoterms = toggle(incoterms, t))}>{t}</button>{/each}</div></fieldset>
		<div class="rq-two">
			<FormField label="Loading port" optional>{#snippet children({ id })}<div class="inp"><input {id} bind:value={port} maxlength="100" /></div>{/snippet}</FormField>
			<FormField label="Packing" optional>{#snippet children({ id })}<div class="inp"><input {id} bind:value={packing} maxlength="300" /></div>{/snippet}</FormField>
			<FormField label="Lead time from (days)" optional error={errors.lead_time_min_days}>{#snippet children({ id })}<div class="inp"><input {id} inputmode="numeric" bind:value={leadMin} /></div>{/snippet}</FormField>
			<FormField label="Lead time to (days)" optional error={errors.lead_time_max_days}>{#snippet children({ id })}<div class="inp"><input {id} inputmode="numeric" bind:value={leadMax} /></div>{/snippet}</FormField>
		</div>
		<label class="row g8"><Switch bind:checked={samples} label="Samples available" /> Samples available</label>
		<label class="row g8"><Switch bind:checked={lc} label="Accepts letter of credit" /> Accepts letter of credit</label>
		<fieldset class="fld"><legend>Certifications</legend><div class="chips">{#each CERTS as [v, l] (v)}<button type="button" class="chip" class:on={certs.includes(v)} aria-pressed={certs.includes(v)} onclick={() => (certs = toggle(certs, v))}>{l}</button>{/each}</div></fieldset>
	</fieldset>

	<fieldset class="card ac-card" disabled={!canEdit}>
		<h2>Specifications</h2>
		{#each specs as s, i (i)}
			<div class="row g8" style="flex-wrap:wrap">
				<div class="inp" style="flex:1;min-width:140px"><input aria-label="Label" placeholder="Grain length" bind:value={s.label} maxlength="60" /></div>
				<div class="inp" style="flex:2;min-width:180px"><input aria-label="Value" placeholder="8.3 mm" bind:value={s.value} maxlength="200" /></div>
				<button type="button" class="btn btn-t sm" onclick={() => (specs = specs.filter((_, k) => k !== i))}>Remove</button>
			</div>
		{/each}
		{#if specs.length < 30}<div><button type="button" class="btn btn-o sm" onclick={() => (specs = [...specs, { label: '', value: '' }])}>Add specification</button></div>{/if}
	</fieldset>

	{#if canEdit}<div class="row g8" style="justify-content:flex-end"><Button type="submit" loading={busy}>{p ? 'Save product' : 'Create product'}</Button></div>{/if}
</form>

{#if p}
	<div class="col" style="gap:20px;max-width:820px;margin-top:20px">
		<section class="card ac-card">
			<h2>Pictures <span class="muted sm">{p.images.length} of 8</span></h2>
			<div class="sl-grid" style="grid-template-columns:repeat(auto-fill,minmax(130px,1fr))">
				{#each p.images as im, i (im.id)}
					<figure style="margin:0"><img src={im.urls.thumb} alt={im.alt_text ?? ''} style="width:100%;aspect-ratio:1;object-fit:cover;border-radius:8px" />
						{#if canEdit}<figcaption class="row g8" style="justify-content:space-between">
							<span>{i === 0 ? 'Main' : i + 1}</span>
							<span><button type="button" class="btn btn-t sm" aria-label="Move earlier" disabled={i === 0 || busy} onclick={() => move(i, -1)}>←</button><button type="button" class="btn btn-t sm" aria-label="Move later" disabled={i === p.images.length - 1 || busy} onclick={() => move(i, 1)}>→</button><button type="button" class="btn btn-t sm" disabled={busy} onclick={() => void media(() => call<ProductSelf>('DELETE', `store/products/${p!.id}/images/${im.id}`), 'Picture removed')}>Delete</button></span>
						</figcaption>{/if}
					</figure>
				{/each}
			</div>
			{#if canEdit && p.images.length < 8}<label class="btn btn-o">Add picture<input type="file" hidden accept="image/png,image/jpeg,image/webp" onchange={addImage} disabled={busy} /></label>{/if}
			<p class="muted sm">Use clear pictures of the product itself. The first one is the cover.</p>
		</section>

		<section class="card ac-card">
			<h2>Documents <span class="muted sm">{p.documents.length} of 10</span></h2>
			<ul class="plain">{#each p.documents as d (d.id)}
				<li class="row g8" style="justify-content:space-between"><span>{DOC_KINDS.find((k) => k[0] === d.kind)?.[1] ?? d.kind} · {d.original_name ?? ''} <span class="chip">{d.access === 'public' ? 'Public' : 'Verified importers'}</span> <span class="chip">{d.status}</span></span>
					{#if canEdit}<button type="button" class="btn btn-t sm" disabled={busy} onclick={() => void media(() => call<ProductSelf>('DELETE', `store/products/${p!.id}/documents/${d.id}`), 'Document removed')}>Remove</button>{/if}</li>
			{/each}</ul>
			{#if canEdit && p.documents.length < 10}
				<div class="row g8" style="flex-wrap:wrap;align-items:end">
					<div class="inp sel"><select aria-label="Document type" bind:value={docKind}>{#each DOC_KINDS as [v, l] (v)}<option value={v}>{l}</option>{/each}</select></div>
					<div class="inp sel"><select aria-label="Who can open it" bind:value={docAccess}><option value="verified_importers">Verified importers only</option><option value="public">Everyone</option></select></div>
					<label class="btn btn-o">Upload<input type="file" hidden accept="application/pdf,image/png,image/jpeg" onchange={addDoc} disabled={busy} /></label>
				</div>
			{/if}
		</section>

		{#if canEdit}
			<section class="card ac-card">
				<h2>Visibility</h2>
				{#if p.status === 'published'}<p class="muted sm">Buyers can find this product.</p><div><Button variant="outline" onclick={() => publish(false)} loading={busy}>Hide product</Button></div>
				{:else}<p class="muted sm">Save your changes first, then publish. A product needs a category, a minimum order, a price (or “on request”) and at least one picture.</p><div><Button onclick={() => publish(true)} loading={busy}>Publish product</Button></div>{/if}
			</section>
		{/if}
	</div>
{/if}
