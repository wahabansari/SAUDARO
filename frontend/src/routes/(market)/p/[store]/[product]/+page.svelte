<script lang="ts">
	import Accordion from '$lib/ui/Accordion.svelte';
	import { onMount } from 'svelte';
	import { fade } from 'svelte/transition';
	import CaretRight from 'phosphor-svelte/lib/CaretRight';
	import SealCheck from 'phosphor-svelte/lib/SealCheck';
	import Handshake from 'phosphor-svelte/lib/Handshake';
	import FileText from 'phosphor-svelte/lib/FileText';
	import ChatCircle from 'phosphor-svelte/lib/ChatCircle';
	import Package from 'phosphor-svelte/lib/Package';
	import Flask from 'phosphor-svelte/lib/Flask';
	import LockKey from 'phosphor-svelte/lib/LockKey';
	import DownloadSimple from 'phosphor-svelte/lib/DownloadSimple';
	import MagnifyingGlassPlus from 'phosphor-svelte/lib/MagnifyingGlassPlus';
	import CaretDown from 'phosphor-svelte/lib/CaretDown';
	import Arrow from '$lib/ui/Arrow.svelte';
	import Star from 'phosphor-svelte/lib/Star';
	import X from 'phosphor-svelte/lib/X';
	import Art from '$lib/ui/market/Art.svelte';
	import Heart from '$lib/ui/market/Heart.svelte';
	import Money from '$lib/ui/market/Money.svelte';
	import Stars from '$lib/ui/market/Stars.svelte';
	import VerifiedBadge from '$lib/ui/market/VerifiedBadge.svelte';
	import ProductCard from '$lib/ui/market/ProductCard.svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	import ReportDialog from '$lib/ui/market/ReportDialog.svelte';
	import Flag from 'phosphor-svelte/lib/Flag';
	import { countryName, initials, kindLabel, leadTime, percent, qty } from '$lib/market/format';
	import { goto } from '$app/navigation';
	import { chatAboutProduct } from '$lib/chat/open';
	import { currency, gate, toasts } from '$lib/market/state.svelte';
	import type { DocumentRow } from '$lib/market/types';

	let { data } = $props();
	const p = $derived(data.detail);
	const st = $derived(data.storeDetail);
	const tr = $derived(p.trade);
	let active = $state(0);
	let zoom = $state(false);
	let quantity = $state('');
	let busy = $state<string | null>(null);
	let tab = $state('overview');
	let reporting = $state(false);

	const images = $derived(p.images);
	const lead = $derived(leadTime(tr.lead_time_days));
	const moq = $derived(tr.moq ? Number(tr.moq.qty) : null);
	const unit = $derived(p.price.unit ?? tr.moq?.unit ?? null);
	$effect(() => {
		if (quantity === '' && moq) quantity = String(Math.round(moq));
	});
	const n = $derived(Number(quantity.replace(/[^\d.]/g, '')) || 0);
	const tier = $derived(
		[...p.tiers].reverse().find((t) => n >= t.min_qty && (t.max_qty === null || n <= t.max_qty)) ?? p.tiers.find((t) => n < t.min_qty) ?? null
	);
	const unitPrice = $derived(tier ? Number(tier.unit_price) : p.price.min !== null ? Number(p.price.min) : null);
	const total = $derived(unitPrice !== null && n > 0 ? currency.convert(n * unitPrice, p.price.currency) : null);
	const fmt = (v: number) => v.toLocaleString('en-US', { maximumFractionDigits: v >= 100 ? 0 : 2 });
	const lowest = $derived(p.tiers.length ? Math.min(...p.tiers.map((t) => Number(t.unit_price))) : null);

	// Reports one view after the product has been on screen for 3 seconds.
	onMount(() => {
		const t = setTimeout(() => {
			void fetch(`/api/v1/products/${data.store}/${p.slug}/view`, { method: 'POST', headers: { origin: location.origin, 'content-type': 'application/json' }, body: '{}' }).catch(() => {});
		}, 3000);
		return () => clearTimeout(t);
	});

	const sections = $derived([
		['overview', 'Overview', null],
		['documents', 'Documents', p.documents.length || null],
		['exporter', 'Exporter', null],
		['shipping', 'Shipping and payment', null],
		['reviews', 'Reviews', data.reviews?.count || null],
		['faq', 'FAQ', null]
	] as Array<[string, string, number | null]>);
	onMount(() => {
		const els = sections.map(([id]) => document.getElementById(id)).filter(Boolean) as HTMLElement[];
		let timer: ReturnType<typeof setTimeout>;
		const io = new IntersectionObserver(
			(entries) => {
				const top = entries.filter((e) => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top)[0];
				if (top) {
					clearTimeout(timer);
					timer = setTimeout(() => (tab = top.target.id), 100);
				}
			},
			{ rootMargin: '-130px 0px -60% 0px' }
		);
		els.forEach((e) => io.observe(e));
		return () => io.disconnect();
	});

	function ask(what: string, reason: string) {
		if (!data.signedIn) return gate.show(reason);
		if (what === 'Requesting a sample') return void goto(`/samples/new?product=${p.id}&store=${p.store.slug}&slug=${p.slug}`);
		if (what === 'Asking a question') return void chatAboutProduct(p.id);
		void goto('/rfqs/new');
	}
	async function openDoc(d: DocumentRow) {
		if (d.locked) {
			if (!data.signedIn) return gate.show('to open this document');
			return toasts.push('This document opens once your company reaches verification Level 1.');
		}
		busy = d.id;
		try {
			const res = await fetch(`/api/v1/products/${data.store}/${p.slug}/documents/${d.id}/link`, { method: 'POST', headers: { origin: location.origin, 'content-type': 'application/json' }, body: '{}' });
			if (res.status === 401) return gate.show('to open this document');
			if (!res.ok) throw new Error(String(res.status));
			const { url } = (await res.json()) as { url: string };
			location.assign(url);
			toasts.push('Downloaded');
		} catch {
			toasts.push('We could not open that file. Try again.');
		} finally {
			busy = null;
		}
	}
	const expired = (d: DocumentRow) => d.valid_to !== null && new Date(d.valid_to) < new Date();
	const month = (iso: string) => new Date(iso).toLocaleDateString('en-GB', { month: 'short', year: 'numeric' });
	function key(e: KeyboardEvent) {
		if (!zoom) return;
		if (e.key === 'Escape') zoom = false;
		if (e.key === 'ArrowRight') active = (active + 1) % images.length;
		if (e.key === 'ArrowLeft') active = (active - 1 + images.length) % images.length;
	}
	const scrollTo = (id: string) => {
		tab = id;
		document.getElementById(id)?.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' });
	};
</script>

<svelte:window onkeydown={key} />
<Meta title={`${p.title}${tr.incoterms[0] && tr.port ? `, ${tr.incoterms[0]} ${tr.port}` : ''} - ${p.store.name}`} description={p.summary ?? p.description ?? `${p.title} from ${p.store.name}, listed on Saudaro.`} image={images[0]?.large ?? null} />

<div class="wrap">
	<nav class="crumb" aria-label="Breadcrumb"><a href="/">Home</a><CaretRight size={13} aria-hidden="true" /><a href="/catalog/{p.category.slug}">{p.category.name}</a><CaretRight size={13} aria-hidden="true" /><b>{p.title}</b></nav>

	<div class="top">
		<div class="gal">
			{#if images.length > 1}
				<div class="col g10 thumbs">
					{#each images as img, i (i)}
						<button type="button" class="th" class:on={i === active} aria-label="Show photo {i + 1}" aria-current={i === active} onclick={() => (active = i)}><Art image={img} alt="" ratio="r11" sizes="80px" /></button>
					{/each}
				</div>
			{/if}
			<div class="mainimg">
				<Art image={images[active] ?? null} alt={p.title} ratio="r43" label="No photo yet" sizes="(max-width: 1024px) 100vw, 560px">
					<div class="tags">
						{#if p.store.level >= 2}<span class="tag n"><SealCheck size={13} weight="duotone" aria-hidden="true" />Verified</span>{/if}
						{#if p.price.negotiable}<span class="tag b"><Handshake size={13} weight="duotone" aria-hidden="true" />Negotiable</span>{/if}
					</div>
				</Art>
				{#if images.length}<button type="button" class="zoom ibtn" aria-label="Zoom photo" onclick={() => (zoom = true)}><MagnifyingGlassPlus size={18} aria-hidden="true" weight="duotone" /></button>{/if}
			</div>
		</div>

		<div class="col g20" style="min-width:0">
			<div class="col g10">
				<div class="row g8 wrapf"><VerifiedBadge level={p.store.level} large /></div>
				<h1 style="font-size:30px;line-height:1.2;font-weight:600">{p.title}</h1>
				<a class="row g8 b6" href="/s/{p.store.slug}">{p.store.name}{#if st?.city || p.store.country} · {st?.city ? `${st.city}, ` : ''}{countryName(p.store.country)}{/if}</a>
				<div class="row g16 sm muted wrapf">
					<Stars avg={p.rating.avg} count={p.rating.count} />
					{#if st?.stats.deals_completed}<span>{st.stats.deals_completed} orders</span>{/if}
				</div>
			</div>

			<div class="card pad24 col g16">
				<div>
					<div class="muted sm">Price{tr.incoterms[0] ? ` (${tr.incoterms[0]}${tr.port ? ` ${tr.port}` : ''})` : ''}</div>
					<div style="font:700 30px var(--f)"><Money price={p.price} {unit} /></div>
				</div>
				{#if p.tiers.length}
					<div class="tiers" aria-label="Price tiers">
						{#each p.tiers as t (t.min_qty)}
							<button type="button" class="tier" class:on={tier === t} aria-pressed={tier === t} onclick={() => (quantity = String(t.min_qty))}><div class="muted xs">{qty(t.min_qty)}{t.max_qty ? ` – ${qty(t.max_qty)}` : '+'} {unit ?? ''}</div><div class="b6"><Money price={{ currency: p.price.currency, min: t.unit_price, max: t.unit_price, on_request: false }} /></div><div class="muted xs">per {unit ?? 'unit'}</div></button>
						{/each}
						{#if p.tiers_locked}
							<button type="button" class="tier lock" onclick={() => gate.show('to see all prices')}><LockKey size={16} weight="duotone" aria-hidden="true" /><span class="sm b6">Sign in to see all prices</span></button>
						{/if}
					</div>
				{/if}
				{#if unitPrice !== null}
					<div class="est col g10">
						<div class="row sp"><b class="sm">Estimate your order</b><span class="muted xs">Indicative, final price in quotation</span></div>
						<div class="row g10">
							<div class="inp" style="max-width:190px"><input type="text" inputmode="decimal" aria-label="Quantity" placeholder="Quantity" bind:value={quantity} />{#if unit}<span class="sfx">{unit}</span>{/if}</div>
							<span class="muted">×</span><b><Money price={{ currency: p.price.currency, min: String(unitPrice), max: String(unitPrice), on_request: false }} /></b>
						</div>
						<div class="row sp" aria-live="polite"><span class="muted sm">Estimated total{tr.incoterms[0] ? `, ${tr.incoterms[0]}` : ''}</span><b style="font-size:18px">{total ? `${total.converted ? 'about ' : ''}${total.code} ${fmt(total.value)}` : '—'}</b></div>
						{#if moq && n > 0 && n < moq}<p class="hint">Below the minimum order of {qty(moq)} {unit ?? ''}.</p>{/if}
					</div>
				{/if}
				<div class="facts">
					{#if tr.moq}<div><div class="muted xs">MOQ</div><b>{qty(tr.moq.qty)} {tr.moq.unit}</b></div>{/if}
					{#if tr.incoterms.length}<div><div class="muted xs">Incoterm</div><b>{tr.incoterms.join(', ')}{tr.port ? ` ${tr.port}` : ''}</b></div>{/if}
					{#if tr.hs_code}<div><div class="muted xs">HS code</div><b>{tr.hs_code}</b></div>{/if}
					{#if lead}<div><div class="muted xs">Lead time</div><b>{lead}</b></div>{/if}
					{#if tr.packing}<div><div class="muted xs">Packing</div><b>{tr.packing}</b></div>{/if}
					{#if st?.stats.avg_reply_hours}<div><div class="muted xs">Response</div><b>Within {Math.round(Number(st.stats.avg_reply_hours))} hrs</b></div>{/if}
				</div>
			</div>

			<div class="row g10 wrapf">
				<button class="btn btn-p btn-lg" type="button" onclick={() => ask('Requesting a quotation', 'to request a quotation')}><FileText size={18} weight="duotone" aria-hidden="true" />Request quotation</button>
				<button class="btn btn-o btn-lg" type="button" onclick={() => ask('Asking a question', 'to ask the exporter a question')}><ChatCircle size={18} weight="duotone" aria-hidden="true" />Ask a question</button>
				<Heart kind="products" id={p.id} label={p.title} />
			</div>
			<div class="row g20 wrapf sm">
				{#if tr.samples_available}<button type="button" class="lnkb row g8" onclick={() => ask('Requesting a sample', 'to request a sample')}><Flask size={16} weight="duotone" aria-hidden="true" />Request a sample</button>{/if}
				{#if p.price.negotiable}<span class="row g8"><Handshake size={16} weight="duotone" aria-hidden="true" />Price negotiable</span>{/if}
			</div>
		</div>
	</div>

	<div class="tabs sticky" role="tablist" aria-label="Product sections">
		{#each sections as [id, label, count] (id)}
			<a href="#{id}" class:on={tab === id} role="tab" aria-selected={tab === id} onclick={(e) => { e.preventDefault(); scrollTo(id); }}>{label}{#if count}<span class="tag">{count}</span>{/if}</a>
		{/each}
		<span class="grow"></span>
		{#if lowest !== null}<span class="row g12 only-lg"><span class="sm muted">From <b style="color:var(--ink)">{p.price.currency} {fmt(lowest)}{unit ? ` / ${unit}` : ''}</b></span><button class="btn btn-p btn-sm" type="button" onclick={() => ask('Requesting a quotation', 'to request a quotation')}>Request quotation</button></span>{/if}
	</div>

	<section id="overview" class="blk">
		<h2>Overview</h2>
		<div class="two">
			<div class="col g16">
				{#if p.description || p.summary}<p style="line-height:1.65;white-space:pre-line">{p.description ?? p.summary}</p>{/if}
				{#if p.certifications.length}<div class="row g8 wrapf">{#each p.certifications as c (c.code)}<span class="tag {c.verified ? 'n' : ''}">{#if c.verified}<SealCheck size={13} weight="duotone" aria-hidden="true" />{/if}{c.name}</span>{/each}</div>{/if}
			</div>
			{#if p.specs.length}<div class="card">{#each p.specs as s (s.label)}<div class="row sp spec"><span class="muted">{s.label}</span><b>{s.value}</b></div>{/each}</div>{/if}
		</div>
	</section>

	<section id="documents" class="blk">
		<h2>Documents</h2>
		<p class="muted" style="margin-bottom:16px">Certificates are checked by Saudaro. Some files are visible to verified importers only.</p>
		{#if p.documents.length}
			<div class="grid3">
				{#each p.documents as d (d.id)}
					<div class="card lift row g12 doc" class:exp={expired(d)}>
						<span class="t-b ic"><FileText size={22} weight="duotone" aria-hidden="true" /></span>
						<span class="grow"><b>{kindLabel(d.kind)}</b><div class="muted sm">{d.valid_to ? (expired(d) ? 'Expired ' : 'Valid to ') + month(d.valid_to) : 'No expiry'}{d.checked_by_staff ? ' · Checked' : ''}</div></span>
						{#if expired(d)}<span class="tag">Expired</span>
						{:else}<button type="button" class="tag {d.locked ? '' : 'b'}" disabled={busy === d.id} onclick={() => openDoc(d)}>{#if d.locked}<LockKey size={13} aria-hidden="true" weight="duotone" />Verified importers{:else}<DownloadSimple size={13} aria-hidden="true" weight="duotone" />{busy === d.id ? 'Opening…' : 'Download'}{/if}</button>{/if}
					</div>
				{/each}
			</div>
		{:else}<p class="muted">The exporter has not added documents to this product yet.</p>{/if}
	</section>

	<section id="exporter" class="blk">
		<h2>Exporter</h2>
		<div class="card pad24 row sp g24 wrapf">
			<div class="row g16"><span class="avatar" style="width:56px;height:56px;font-size:18px">{initials(p.store.name)}</span>
				<span><div class="row g8"><h3 style="font-size:18px">{p.store.name}</h3><VerifiedBadge level={p.store.level} /></div><div class="muted sm">{st?.city ? `${st.city}, ` : ''}{countryName(p.store.country)}{st && st.years_on_saudaro > 0 ? ` · On Saudaro ${st.years_on_saudaro} years` : ''}</div></span></div>
			{#if st}
				<div class="row g28 wrapf">
					{#if percent(st.stats.response_rate)}<div class="stat"><b>{percent(st.stats.response_rate)}</b><span>Response rate</span></div>{/if}
					{#if percent(st.stats.on_time_rate)}<div class="stat"><b>{percent(st.stats.on_time_rate)}</b><span>On-time shipment</span></div>{/if}
					{#if st.stats.deals_completed}<div class="stat"><b>{st.stats.deals_completed}</b><span>Orders completed</span></div>{/if}
				</div>
			{/if}
			<a class="btn btn-o" href="/s/{p.store.slug}">Visit store<Arrow /></a>
		</div>
	</section>

	<section id="shipping" class="blk">
		<h2>Shipping and payment</h2>
		<div class="two">
			<div class="card pad24 col g16"><div class="row g10"><span class="t-b ic sm2"><Package size={18} weight="duotone" aria-hidden="true" /></span><h3>Shipping</h3></div>
				{#if tr.port}<div class="row sp"><span class="muted">Loading port</span><b>{tr.port}</b></div>{/if}
				{#if tr.incoterms.length}<div class="row sp"><span class="muted">Incoterms</span><b>{tr.incoterms.join(', ')}</b></div>{/if}
				{#if lead}<div class="row sp"><span class="muted">Lead time</span><b>{lead}</b></div>{/if}
				{#if tr.origin_country}<div class="row sp"><span class="muted">Origin</span><b>{countryName(tr.origin_country)}</b></div>{/if}
				<div class="row sp"><span class="muted">Samples</span><b>{tr.samples_available ? 'Available on request' : 'Not offered'}</b></div>
			</div>
			<div class="card pad24 col g16"><div class="row g10"><span class="t-v ic sm2"><FileText size={18} weight="duotone" aria-hidden="true" /></span><h3>Payment</h3></div>
				<div class="row sp"><span class="muted">Accepts L/C</span><b>{tr.accepts_lc ? 'Yes' : 'On request'}</b></div>
				<div class="row sp"><span class="muted">Currency</span><b>{p.price.currency}</b></div>
				<div class="row sp"><span class="muted">Price</span><b>{p.price.negotiable ? 'Negotiable' : 'Fixed'}</b></div>
				<div class="row sp"><span class="muted">Payment status</span><b>Recorded in your order</b></div>
			</div>
		</div>
	</section>

	<section id="reviews" class="blk">
		<h2>Reviews</h2>
		{#if data.reviews && data.reviews.count > 0}
			<div class="two rev">
				<div class="card pad24 col g16">
					<div class="row g12"><span style="font:700 40px var(--f)">{Number(data.reviews.average).toFixed(1)}</span><span class="muted">{data.reviews.count} reviews</span></div>
					{#each [5, 4, 3, 2, 1] as s (s)}
						{@const c = data.reviews.breakdown[String(s)] ?? 0}
						<div class="row g10 sm"><span style="width:10px">{s}</span><div class="bar"><div style="width:{(c / data.reviews.count) * 100}%"></div></div><span class="muted" style="width:24px;text-align:right">{c}</span></div>
					{/each}
					<p class="hint">Reviews come only from completed orders.</p>
				</div>
				<div class="col g16">
					{#each data.reviews.items as r, i (i)}
						<div class="card pad24 col g10">
							<div class="row sp"><span class="row g10"><span class="avatar round">{initials(r.author ?? 'Buyer')}</span><span><b>{r.author ?? 'Verified buyer'}</b><div class="muted xs">Verified buyer{r.country ? ` · ${countryName(r.country)}` : ''}, {month(r.month + '-01')}</div></span></span>
								<span class="row g4" aria-label="{r.rating} out of 5">{#each Array(5) as _, k (k)}<Star size={15} weight={k < r.rating ? 'fill' : 'regular'} color="#E8A317" aria-hidden="true" />{/each}</span></div>
							{#if r.text}<p class="muted">{r.text}</p>{/if}
						</div>
					{/each}
				</div>
			</div>
		{:else}<p class="muted">Reviews come only from completed orders. This product has none yet.</p>{/if}
	</section>

	{#if p.faq.length}
		<section id="faq" class="blk">
			<h2>Questions about this product</h2>
			<Accordion items={p.faq.map((x) => ({ q: x.question, a: x.answer }))} open={[p.faq[0].question]} />
		</section>
	{:else}<span id="faq"></span>{/if}

	<div class="row" style="padding-top:12px"><button type="button" class="lnkb row g8 sm" onclick={() => (reporting = true)}><Flag size={15} weight="duotone" aria-hidden="true" />Report this listing</button></div>

	<section class="blk">
		<h2 style="margin-bottom:20px">How ordering works</h2>
		<div class="grid4">
			{#each [['1. Send RFQ', 'Quantity, port and target price', 't-b'], ['2. Negotiate', 'Compare quotes in one thread', 't-v'], ['3. Confirm order', 'Proforma invoice and L/C', 't-a'], ['4. Track shipment', 'Documents and milestones', 't-g']] as [a, b, tone] (a)}
				<div class="card pad24 col g12 lift"><span class="avatar {tone}" style="width:44px;height:44px"><Package size={20} weight="duotone" aria-hidden="true" /></span><div><b style="font-size:15px">{a}</b><div class="muted sm" style="margin-top:2px">{b}</div></div></div>
			{/each}
		</div>
	</section>

	{#if p.related.length}
		<section class="blk" style="padding-bottom:64px">
			<div class="sh"><div><h2>Similar listings</h2></div><a class="more" href="/catalog/{p.category.slug}">View all<Arrow /></a></div>
			<div class="grid4">{#each p.related.slice(0, 4) as r (r.id)}<ProductCard p={r} signedIn={data.signedIn} />{/each}</div>
		</section>
	{/if}
</div>

<ReportDialog bind:open={reporting} targetType="product" targetId={p.id} signedIn={data.signedIn} />

{#if zoom && images.length}
	<div class="zb" transition:fade={{ duration: 180 }} role="dialog" aria-modal="true" aria-label="Photo viewer" onclick={() => (zoom = false)}>
		<button class="ibtn zx" type="button" aria-label="Close" onclick={() => (zoom = false)}><X size={18} aria-hidden="true" weight="duotone" /></button>
		<img src={images[active].large} alt={p.title} onclick={(e) => e.stopPropagation()} />
	</div>
{/if}

{#if lowest !== null}
	<div class="mbar"><div class="col"><span class="xs muted">From</span><b>{p.price.currency} {fmt(lowest)}{unit ? ` / ${unit}` : ''}</b></div><button class="btn btn-p" type="button" onclick={() => ask('Requesting a quotation', 'to request a quotation')}>Request quotation</button></div>
{/if}

<style>
	.top {
		display: grid;
		grid-template-columns: minmax(0, 1.05fr) minmax(0, 1fr);
		gap: 40px;
		padding-bottom: 32px;
	}
	.gal {
		display: flex;
		gap: 12px;
		align-items: flex-start;
	}
	.thumbs {
		width: 76px;
		flex: none;
	}
	.th {
		padding: 0;
		border: 2px solid transparent;
		border-radius: 10px;
		background: none;
		cursor: pointer;
		transition: border-color 150ms;
	}
	.th.on {
		border-color: var(--brand);
	}
	.mainimg {
		position: relative;
		flex: 1;
		min-width: 0;
	}
	.zoom {
		position: absolute;
		right: 10px;
		bottom: 10px;
		background: #fff;
	}
	.tiers {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(110px, 1fr));
		gap: 10px;
	}
	.tier {
		text-align: left;
		font: inherit;
		color: inherit;
		cursor: pointer;
		border: 1px solid var(--line2);
		border-radius: 12px;
		padding: 10px 12px;
		background: #fff;
		transition: background-color 150ms, border-color 150ms;
	}
	.tier:hover {
		border-color: var(--brand);
	}
	.tier.on {
		background: var(--tint);
		border-color: var(--brand);
	}
	.tier.lock {
		display: flex;
		align-items: center;
		justify-content: center;
		gap: 8px;
		text-align: left;
		cursor: pointer;
		filter: none;
		background: var(--s1);
		color: var(--brand);
	}
	.est {
		background: var(--s1);
		border-radius: 12px;
		padding: 14px;
	}
	.facts {
		display: grid;
		grid-template-columns: repeat(3, minmax(0, 1fr));
		gap: 14px 18px;
		padding-top: 16px;
		border-top: 1px solid var(--line);
	}
	.lnkb {
		background: none;
		border: 0;
		color: var(--brand);
		cursor: pointer;
		font: inherit;
		font-weight: 600;
	}
	.sticky {
		position: sticky;
		top: 72px;
		background: #fff;
		z-index: 40;
		overflow-x: auto;
		white-space: nowrap;
	}
	.blk {
		padding: 40px 0 8px;
		scroll-margin-top: 130px;
	}
	.blk h2 {
		font-size: 24px;
		margin-bottom: 16px;
	}
	.two {
		display: grid;
		grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
		gap: 24px;
		align-items: start;
	}
	.rev {
		grid-template-columns: 340px minmax(0, 1fr);
	}
	.spec {
		padding: 12px 18px;
		border-bottom: 1px solid var(--line);
	}
	.spec:last-child {
		border-bottom: 0;
	}
	.grid3 {
		display: grid;
		grid-template-columns: repeat(3, minmax(0, 1fr));
		gap: 14px;
	}
	.grid4 {
		display: grid;
		grid-template-columns: repeat(4, minmax(0, 1fr));
		gap: 16px;
	}
	.doc {
		padding: 16px;
	}
	.doc.exp {
		opacity: 0.6;
	}
	.doc button.tag {
		cursor: pointer;
	}
	.ic {
		width: 44px;
		height: 44px;
		border-radius: 12px;
		display: grid;
		place-items: center;
		flex: none;
	}
	.sm2 {
		width: 34px;
		height: 34px;
		border-radius: 10px;
	}
	.bar {
		flex: 1;
		height: 8px;
		border-radius: 99px;
		background: var(--s2);
		overflow: hidden;
	}
	.bar > div {
		height: 100%;
		background: #e8a317;
		border-radius: 99px;
	}
	.zb {
		position: fixed;
		inset: 0;
		background: rgba(11, 27, 58, 0.85);
		z-index: 220;
		display: grid;
		place-items: center;
		padding: 24px;
	}
	.zb img {
		max-width: min(1200px, 100%);
		max-height: 90vh;
		border-radius: 12px;
	}
	.zx {
		position: absolute;
		right: 20px;
		top: 20px;
	}
	.mbar {
		display: none;
	}
	@media (max-width: 1024px) {
		.top,
		.two,
		.rev {
			grid-template-columns: 1fr;
		}
		.grid3 {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}
		.grid4 {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}
		.only-lg {
			display: none;
		}
	}
	@media (max-width: 640px) {
		.gal {
			flex-direction: column-reverse;
		}
		.thumbs {
			flex-direction: row;
			width: auto;
			overflow-x: auto;
		}
		.th {
			width: 64px;
			flex: none;
		}
		.facts,
		.grid3,
		.grid4 {
			grid-template-columns: 1fr;
		}
		.mbar {
			position: fixed;
			left: 0;
			right: 0;
			bottom: 0;
			z-index: 80;
			display: flex;
			align-items: center;
			justify-content: space-between;
			padding: 10px 16px;
			background: #fff;
			border-top: 1px solid var(--line2);
		}
	}
	@media (prefers-reduced-motion: reduce) {
		.th,
		.tier {
			transition: none;
		}
	}
</style>
