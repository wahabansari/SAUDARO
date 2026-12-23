<script lang="ts">
	import StateMessage from '$lib/ui/StateMessage.svelte';
	import Package from 'phosphor-svelte/lib/Package';
	import { invalidateAll } from '$app/navigation';
	import Alert from '$lib/ui/Alert.svelte';
	import Dialog from '$lib/ui/rfq/Dialog.svelte';
	import Button from '$lib/ui/Button.svelte';
	import { ApiFail, call, describe } from '$lib/rfq/client';
	import { fmtDate } from '$lib/rfq/format';
	import { toasts } from '$lib/market/state.svelte';

	let { data } = $props();
	const canEdit = $derived(['owner', 'admin', 'sales'].includes(data.role ?? ''));
	let filter = $state('all');
	let q = $state('');
	let busyId = $state<string | null>(null);
	let removing = $state<{ id: string; title: string } | null>(null);
	let removeOpen = $state(false);
	let banner = $state<string | null>(null);
	const rows = $derived(data.items.filter((p) => (filter === 'all' || p.status === filter) && (!q.trim() || p.title.toLowerCase().includes(q.trim().toLowerCase()))));
	const tone = (s: string) => (s === 'published' ? 'ok' : '');

	async function toggle(id: string, publish: boolean) {
		busyId = id;
		banner = null;
		try {
			await call('POST', `store/products/${id}/${publish ? 'publish' : 'unpublish'}`);
			toasts.push(publish ? 'Product published' : 'Product hidden');
			await invalidateAll();
		} catch (e) {
			banner = e instanceof ApiFail && Array.isArray(e.extra.missing) ? `${describe(e)} Missing: ${(e.extra.missing as string[]).join(', ')}.` : describe(e);
		} finally {
			busyId = null;
		}
	}
	async function remove() {
		if (!removing) return;
		busyId = removing.id;
		try {
			await call('DELETE', `store/products/${removing.id}`);
			removeOpen = false;
			toasts.push('Product deleted');
			await invalidateAll();
		} catch (e) {
			banner = describe(e);
			removeOpen = false;
		} finally {
			busyId = null;
		}
	}
</script>

{#if !data.store?.exists}
	<div class="card rq-empty"><h2>Create your store first</h2><p>Products belong to a store.</p><a class="btn btn-p" href="/sell/store">Create your store</a></div>
{:else}
	<section class="card ac-card">
		<div class="row g8" style="justify-content:space-between;flex-wrap:wrap">
			<h2>Products <span class="muted sm">{data.items.length} of {data.store.product_limit}</span></h2>
			{#if canEdit}<a class="btn btn-p" href="/sell/products/new">Add product</a>{/if}
		</div>
		{#if banner}<Alert variant="error">{banner}</Alert>{/if}
		<div class="row g8" style="flex-wrap:wrap">
			<div class="inp" style="flex:1;min-width:200px"><input type="search" placeholder="Search your products" aria-label="Search your products" bind:value={q} /></div>
			<div class="inp sel"><select aria-label="Status" bind:value={filter}><option value="all">All</option><option value="published">Published</option><option value="draft">Draft</option><option value="hidden">Hidden</option></select></div>
		</div>
		{#if !rows.length}<StateMessage icon={Package} title={data.items.length ? 'No product matches' : 'No products yet'} text={data.items.length ? 'Try another word or clear the filter.' : 'Add your first product so buyers can find your store.'} />{:else}
			<div style="overflow-x:auto"><table class="ac-tbl">
				<thead><tr><th>Product</th><th>Status</th><th>Views</th><th>Updated</th><th></th></tr></thead>
				<tbody>{#each rows as p (p.id)}
					<tr>
						<td><a class="row g8" href="/sell/products/{p.id}" style="align-items:center">{#if p.image}<img src={p.image.thumb} alt="" width="40" height="40" style="border-radius:6px;object-fit:cover" />{/if}<b>{p.title}</b></a></td>
						<td><span class="chip {tone(p.status)}">{p.status}</span></td>
						<td>{p.view_count}</td><td>{fmtDate(p.updated_at)}</td>
						<td style="text-align:right;white-space:nowrap">
							{#if canEdit}
								<button type="button" class="btn btn-o sm" disabled={busyId === p.id} onclick={() => void toggle(p.id, p.status !== 'published')}>{p.status === 'published' ? 'Hide' : 'Publish'}</button>
								<button type="button" class="btn btn-t sm" onclick={() => { removing = { id: p.id, title: p.title }; removeOpen = true; }}>Delete</button>
							{/if}
						</td>
					</tr>
				{/each}</tbody>
			</table></div>
		{/if}
	</section>
{/if}

<Dialog bind:open={removeOpen} title="Delete this product?">
	<div class="body"><p>“{removing?.title}” will be removed from your store and from search.</p></div>
	<footer><Button variant="outline" onclick={() => (removeOpen = false)}>Cancel</Button><Button onclick={remove} loading={busyId === removing?.id}>Delete</Button></footer>
</Dialog>
