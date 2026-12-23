<script lang="ts">
	import Check from 'phosphor-svelte/lib/Check';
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
</script>

{#if !s?.exists}
	<div class="card rq-empty"><h2>Open your store</h2><p>Buyers find you by your store page. Create it in two minutes, then add products.</p><a class="btn btn-p btn-lg" href="/sell/store">Create your store</a></div>
{:else}
	<div class="sl-grid">
		<div class="card pad"><small class="muted">Store</small><b style="display:block;font-size:22px">{s.status}</b></div>
		<div class="card pad"><small class="muted">Products</small><b style="display:block;font-size:22px">{live} live / {data.products.length} (limit {s.product_limit})</b></div>
		<div class="card pad"><small class="muted">Views, 30 days</small><b style="display:block;font-size:22px">{data.views}</b></div>
		<div class="card pad"><small class="muted">Verification</small><b style="display:block;font-size:16px">{LEVEL_TEXT[data.verification?.level ?? 1]}</b></div>
	</div>
	<section class="card ac-card" style="margin-top:20px;max-width:560px">
		<h2>Checklist</h2>
		<ul class="ac-check">
			{#each steps as st (st.text)}
				<li class:done={st.ok}><span class="tick">{#if st.ok}<Check size={12} weight="bold" aria-hidden="true" />{/if}</span>{#if st.ok}<span>{st.text}</span>{:else}<a href={st.href}>{st.text}</a>{/if}</li>
			{/each}
		</ul>
	</section>
	<section class="card ac-card" style="margin-top:20px;max-width:560px">
		<h2>Tools</h2>
		<ul class="ac-check" style="list-style:none;padding:0">
			<li><a href="/seller/share">Share your store: links, QR code and quote button</a></li>
			<li><a href="/seller/bulk-upload">Bulk upload products from a spreadsheet</a></li>
			<li><a href="/seller/invite">Invite companies and earn rewards</a></li>
			<li><a href="/invoices">Invoices</a></li>
			<li><a href="/account/plan">Your plan and usage</a></li>
		</ul>
	</section>
{/if}
