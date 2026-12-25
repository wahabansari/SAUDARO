<script lang="ts">
	import Check from 'phosphor-svelte/lib/Check';
	import Storefront from 'phosphor-svelte/lib/Storefront';
	import Package from 'phosphor-svelte/lib/Package';
	import Eye from 'phosphor-svelte/lib/Eye';
	import SealCheck from 'phosphor-svelte/lib/SealCheck';
	import ShareNetwork from 'phosphor-svelte/lib/ShareNetwork';
	import UploadSimple from 'phosphor-svelte/lib/UploadSimple';
	import Gift from 'phosphor-svelte/lib/Gift';
	import Receipt from 'phosphor-svelte/lib/Receipt';
	import Crown from 'phosphor-svelte/lib/Crown';
	import { LEVEL_TEXT } from '$lib/sell/types';

	let { data } = $props();
	const s = $derived(data.store);
	const live = $derived(data.products.filter((p) => p.status === 'published').length);
	const steps = $derived([
		{ ok: Boolean(s?.exists), text: 'Create your store', href: '/sell/store' },
		{ ok: Boolean(s?.logo), text: 'Add your logo', href: '/sell/store' },
		{ ok: data.products.length >= 3, text: 'Add 3 products', href: '/sell/products/new' },
		{ ok: live > 0, text: 'Publish a product', href: '/sell/products' },
		{ ok: data.certs.length > 0, text: 'Upload a certificate', href: '/sell/certificates' },
		{ ok: (data.verification?.level ?? 1) >= 2, text: 'Get verified to Level 2', href: '/sell/verification' },
		{ ok: s?.status === 'published', text: 'Publish your store', href: '/sell/store' }
	]);
	const done = $derived(steps.filter((x) => x.ok).length);
	const TOOLS = [
		{ href: '/seller/share', icon: ShareNetwork, title: 'Share your store', text: 'Links, QR code and quote button' },
		{ href: '/seller/bulk-upload', icon: UploadSimple, title: 'Bulk upload', text: 'Add products from a spreadsheet' },
		{ href: '/seller/invite', icon: Gift, title: 'Invite and earn', text: 'Invite companies and earn rewards' },
		{ href: '/invoices', icon: Receipt, title: 'Invoices', text: 'Proforma and final invoices' },
		{ href: '/account/plan', icon: Crown, title: 'Your plan', text: 'Plan and usage' }
	];
</script>

{#if !s?.exists}
	<div class="card rq-empty"><h2>Open your store</h2><p>Buyers find you by your store page. Create it in two minutes, then add products.</p><a class="btn btn-p btn-lg" href="/sell/store">Create your store</a></div>
{:else}
	<div class="sl-grid">
		<div class="sl-stat"><span class="sl-ic"><Storefront size={22} weight="duotone" aria-hidden="true" /></span><span><small>Store</small><b style="text-transform:capitalize">{s.status}</b></span></div>
		<div class="sl-stat"><span class="sl-ic"><Package size={22} weight="duotone" aria-hidden="true" /></span><span><small>Products</small><b>{live} live <em>of {data.products.length} · limit {s.product_limit}</em></b></span></div>
		<div class="sl-stat"><span class="sl-ic"><Eye size={22} weight="duotone" aria-hidden="true" /></span><span><small>Views, 30 days</small><b>{data.views}</b></span></div>
		<div class="sl-stat"><span class="sl-ic"><SealCheck size={22} weight="duotone" aria-hidden="true" /></span><span><small>Verification</small><b class="sm">{LEVEL_TEXT[data.verification?.level ?? 1]}</b></span></div>
	</div>
	<div class="sl-cols">
		<section class="card ac-card">
			<div class="row g8" style="justify-content:space-between"><h2>Setup checklist</h2><span class="muted sm">{done} of {steps.length} done</span></div>
			<div class="sl-bar" aria-hidden="true"><i style="width:{(done / steps.length) * 100}%"></i></div>
			<ul class="ac-check">
				{#each steps as st (st.text)}
					<li class:done={st.ok}><span class="tick">{#if st.ok}<Check size={12} weight="bold" aria-hidden="true" />{/if}</span>{#if st.ok}<span>{st.text}</span>{:else}<a href={st.href}>{st.text}</a>{/if}</li>
				{/each}
			</ul>
		</section>
		<section class="card ac-card">
			<h2>Seller tools</h2>
			<div class="sl-tools">
				{#each TOOLS as t (t.href)}<a class="sl-tool" href={t.href}><span class="sl-ic"><t.icon size={20} weight="duotone" aria-hidden="true" /></span><span><b>{t.title}</b><small>{t.text}</small></span></a>{/each}
			</div>
		</section>
	</div>
{/if}
