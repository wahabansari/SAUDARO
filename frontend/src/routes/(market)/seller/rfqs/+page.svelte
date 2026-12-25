<script lang="ts">
	import Meta from '$lib/ui/market/Meta.svelte';
	import Countdown from '$lib/ui/rfq/Countdown.svelte';
	import { countryOf, fmtQty } from '$lib/rfq/format';
	import Storefront from 'phosphor-svelte/lib/Storefront';

	let { data } = $props();
	const tabs = [['all', 'All'], ['new', 'New for you'], ['quoted', 'Quoted']] as const;
</script>

<Meta title="RFQs for my store" description="Requests for quotation that match your store." noindex />

<div class="rq-page"><div class="wrap">
	<div class="ph">
	<nav class="crumb" aria-label="Breadcrumb"><a href="/">Home</a><span aria-hidden="true">›</span><b>RFQs for my store</b></nav>
	<div class="rq-head"><div><h1>RFQs for my store</h1><p>Requests that match your products, certificates and country, or that invite you.</p></div><a class="btn btn-o" href="/board">Browse the board</a></div>
	</div>

	{#if data.noStore}
		<div class="card rq-empty"><Storefront size={36} weight="duotone" aria-hidden="true" /><h2>Create your store to see matching RFQs</h2><p>Only published stores are matched to buying requests.</p><a class="btn btn-p" href="/sell/store">Set up your store</a></div>
	{:else}
		<div class="tabs rq-tabs" role="tablist">
			{#each tabs as [id, label] (id)}<a href="/seller/rfqs{id === 'all' ? '' : `?tab=${id}`}" class:on={data.tab === id} role="tab" aria-selected={data.tab === id}>{label}</a>{/each}
		</div>
		{#if data.items.length === 0}
			<div class="card rq-empty" style="margin-top:16px"><h2>No matching RFQs yet</h2><p>Add products and certificates to match more requests.</p><a class="btn btn-o" href="/sell/products">Open store setup</a></div>
		{:else}
			<div class="card rq-table" style="margin-top:16px">
				<table class="tbl">
					<thead><tr><th scope="col">RFQ</th><th scope="col">Product</th><th scope="col">Quantity</th><th scope="col">Buyer country</th><th scope="col">Closes</th><th scope="col">My quote</th></tr></thead>
					<tbody>
						{#each data.items as r (r.id)}
							<tr class="rq-row">
								<td class="mono">{r.number}</td>
								<td><a class="name" href="/board/{r.number}">{r.product_name}</a></td>
								<td>{fmtQty(r.quantity, r.unit)}</td>
								<td>{countryOf(r.dest_country)}</td>
								<td><Countdown until={r.quotes_due_at} /></td>
								<td>{#if r.quoted}<span class="tag n">Quoted</span>{:else}<a class="btn btn-p btn-sm" href="/board/{r.number}">Quote</a>{/if}</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
			<div class="rq-cards" style="margin-top:16px">
				{#each data.items as r (r.id)}
					<a class="rq-card" href="/board/{r.number}"><b>{r.product_name}</b><div class="meta"><span>{r.number}</span><span>{fmtQty(r.quantity, r.unit)}</span><span>{countryOf(r.dest_country)}</span></div><div class="row" style="justify-content:space-between"><Countdown until={r.quotes_due_at} />{#if r.quoted}<span class="tag n">Quoted</span>{/if}</div></a>
				{/each}
			</div>
		{/if}
	{/if}
</div></div>
