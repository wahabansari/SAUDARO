<script lang="ts">
	import { Dialog } from 'bits-ui';
	import { untrack } from 'svelte';
	import { goto } from '$app/navigation';
	import X from 'phosphor-svelte/lib/X';
	import ChatCircle from 'phosphor-svelte/lib/ChatCircle';
	import VerifiedBadge from './VerifiedBadge.svelte';
	import { countryName, initials, percent } from '$lib/market/format';
	import { compare, gate } from '$lib/market/state.svelte';
	import type { StoreDetail } from '$lib/market/types';

	let { signedIn = false }: { signedIn?: boolean } = $props();
	let loaded = $state<Record<string, StoreDetail>>({});
	let loading = $state(false);
	let failed = $state(false);
	const stores = $derived(compare.slugs.map((slug) => loaded[slug]).filter((s): s is StoreDetail => !!s));
	const NA = 'Not provided';

	// Fetch only the stores we do not hold yet, whenever the dialog is open and the selection changes.
	$effect(() => {
		if (!compare.open) return;
		const missing = compare.slugs.filter((slug) => !untrack(() => loaded[slug]));
		if (!missing.length) return;
		loading = true;
		failed = false;
		void Promise.all(missing.map((slug) => fetch(`/api/v1/stores/${slug}`).then((r) => (r.ok ? (r.json() as Promise<StoreDetail>) : null)).catch(() => null))).then((got) => {
			const ok = got.filter((x): x is StoreDetail => x !== null);
			failed = ok.length < missing.length;
			loaded = { ...loaded, ...Object.fromEntries(ok.map((x) => [x.slug, x])) };
			loading = false;
		});
	});

	const num = (v: string | null) => (v === null ? null : Number(v));
	function best(pick: (s: StoreDetail) => number | null, low = false): string | null {
		const rated = stores.map((s) => [s.slug, pick(s)] as const).filter((r): r is readonly [string, number] => r[1] !== null && r[1] > 0);
		if (rated.length < 2) return null;
		return rated.reduce((a, b) => ((low ? b[1] < a[1] : b[1] > a[1]) ? b : a))[0];
	}
	const fastest = $derived(best((s) => num(s.stats.avg_reply_hours), true));
	const onTime = $derived(best((s) => num(s.stats.on_time_rate)));
	const orders = $derived(best((s) => s.stats.deals_completed));
	const tags = (s: StoreDetail) => [s.slug === fastest && 'Fastest to reply', s.slug === onTime && 'Most on time', s.slug === orders && 'Most orders'].filter(Boolean) as string[];
	const rows: Array<[string, (s: StoreDetail) => string]> = [
		['Location', (s) => `${s.city ? s.city + ', ' : ''}${countryName(s.country)}`],
		['Verification', (s) => ['Not verified', 'Registered', 'Verified', 'Verified+'][s.level] ?? NA],
		['Supplier type', (s) => (s.supplier_type ? s.supplier_type[0].toUpperCase() + s.supplier_type.slice(1) : NA)],
		['Main products', (s) => s.main_products ?? NA],
		['Certificates', (s) => (s.certificates.length ? s.certificates.map((c) => c.name).join(', ') : NA)],
		['Response rate', (s) => percent(s.stats.response_rate) ?? NA],
		['Reply time', (s) => (s.stats.avg_reply_hours ? `Within ${Math.round(Number(s.stats.avg_reply_hours))} h` : NA)],
		['On-time shipment', (s) => percent(s.stats.on_time_rate) ?? NA],
		['Years on Saudaro', (s) => (s.years_on_saudaro > 0 ? String(s.years_on_saudaro) : '< 1')],
		['Orders completed', (s) => (s.stats.deals_completed !== null ? String(s.stats.deals_completed) : NA)],
		['Export markets', (s) => (s.export_markets.length ? String(s.export_markets.length) : NA)],
		['Products listed', (s) => String(s.product_count)]
	];
	const ask = () => {
		compare.open = false;
		if (signedIn) void goto('/rfqs/new');
		else gate.show('to message a seller');
	};
</script>

<Dialog.Root bind:open={compare.open}>
	<Dialog.Portal>
		<Dialog.Overlay class="cmp-ov" />
		<Dialog.Content class="cmp-dlg" aria-describedby={undefined}>
			<header class="cmp-h">
				<div>
					<Dialog.Title class="cmp-t">Compare suppliers</Dialog.Title>
					<p class="muted sm">Figures come from each store’s record on Saudaro. Prices are confirmed in a formal quotation.</p>
				</div>
				<Dialog.Close class="ibtn" aria-label="Close"><X size={16} aria-hidden="true" weight="duotone" /></Dialog.Close>
			</header>
			<div class="cmp-b">
				{#if compare.slugs.length === 0}
					<p class="cmp-empty">Nothing to compare yet. Tap the compare icon on two to four products.</p>
				{:else}
					<table class="cmp-tbl" style="--n:{compare.slugs.length}">
						<thead>
							<tr>
								<td></td>
								{#each compare.slugs as slug (slug)}
									{@const s = stores.find((x) => x.slug === slug)}
									<th scope="col">
										<div class="cmp-s">
											<button class="cmp-x" type="button" aria-label="Remove {s?.name ?? slug}" onclick={() => compare.remove(slug)}><X size={13} aria-hidden="true" weight="duotone" /></button>
											{#if s}
												<span class="avatar">{initials(s.name)}</span>
												<a href="/s/{s.slug}" onclick={() => (compare.open = false)}>{s.name}</a>
												<VerifiedBadge level={s.level} />
												{#each tags(s) as t (t)}<span class="tag b">{t}</span>{/each}
											{:else}
												<span class="sk" style="width:36px;height:36px;border-radius:50%"></span><span class="sk" style="width:110px;height:14px"></span>
											{/if}
										</div>
									</th>
								{/each}
							</tr>
						</thead>
						<tbody>
							{#each rows as [label, get] (label)}
								<tr>
									<th scope="row">{label}</th>
									{#each compare.slugs as slug (slug)}
										{@const s = stores.find((x) => x.slug === slug)}
										{#if s}{@const v = get(s)}<td class:na={v === NA}>{v}</td>{:else}<td><span class="sk" style="width:70%;height:12px"></span></td>{/if}
									{/each}
								</tr>
							{/each}
							<tr class="act">
								<td></td>
								{#each compare.slugs as slug (slug)}<td><button class="btn btn-p btn-sm" type="button" onclick={ask}><ChatCircle size={15} weight="duotone" aria-hidden="true" />Message seller</button></td>{/each}
							</tr>
						</tbody>
					</table>
					{#if failed && !loading}<p class="muted sm" style="padding:12px 24px">Some stores could not be loaded. Close and open compare to try again.</p>{/if}
				{/if}
			</div>
		</Dialog.Content>
	</Dialog.Portal>
</Dialog.Root>

<style>
	:global(.cmp-ov) {
		position: fixed;
		inset: 0;
		z-index: 200;
		background: rgba(11, 27, 58, 0.5);
		backdrop-filter: blur(2px);
	}
	:global(.cmp-ov[data-state='open']) {
		animation: cmp-fade 0.2s ease;
	}
	:global(.cmp-dlg) {
		position: fixed;
		z-index: 201;
		left: 50%;
		top: 50%;
		transform: translate(-50%, -50%);
		width: min(1040px, calc(100vw - 32px));
		max-height: calc(100dvh - 48px);
		display: flex;
		flex-direction: column;
		background: #fff;
		border-radius: 16px;
		box-shadow: 0 30px 80px -20px rgba(11, 27, 58, 0.45);
		overflow: hidden;
	}
	:global(.cmp-dlg[data-state='open']) {
		animation: cmp-pop 0.24s cubic-bezier(0.2, 0.8, 0.2, 1);
	}
	.cmp-h {
		display: flex;
		justify-content: space-between;
		align-items: flex-start;
		gap: 16px;
		padding: 20px 24px;
		border-bottom: 1px solid var(--line);
		background: #f6f8fb;
	}
	:global(.cmp-t) {
		font-size: 20px;
		font-weight: 600;
		margin: 0 0 2px;
	}
	.cmp-b {
		overflow: auto;
	}
	.cmp-empty {
		padding: 48px 24px;
		text-align: center;
		color: var(--muted);
	}
	.cmp-tbl {
		width: 100%;
		border-collapse: collapse;
		table-layout: fixed;
		min-width: calc(150px + var(--n) * 200px);
	}
	.cmp-tbl th,
	.cmp-tbl td {
		padding: 13px 20px;
		text-align: left;
		vertical-align: top;
		font-size: 14px;
		font-weight: 400;
		border-bottom: 1px solid var(--line);
	}
	.cmp-tbl thead th,
	.cmp-tbl thead td {
		position: sticky;
		top: 0;
		z-index: 1;
		background: #fff;
		padding-top: 20px;
	}
	.cmp-tbl tbody th {
		width: 150px;
		color: var(--muted);
		font-weight: 400;
	}
	.cmp-tbl tbody tr {
		transition: background-color 0.15s ease;
	}
	.cmp-tbl tbody tr:hover {
		background: #f8fafd;
	}
	.cmp-tbl tr.act td,
	.cmp-tbl tr.act:hover {
		border-bottom: 0;
		background: transparent;
	}
	.cmp-s {
		position: relative;
		display: flex;
		flex-direction: column;
		align-items: flex-start;
		gap: 8px;
		padding-right: 20px;
	}
	.cmp-s a {
		font-weight: 600;
		color: var(--ink);
	}
	.cmp-s a:hover {
		color: var(--brand);
	}
	.cmp-x {
		position: absolute;
		top: 0;
		right: 0;
		display: grid;
		place-items: center;
		width: 22px;
		height: 22px;
		border: 0;
		border-radius: 50%;
		background: none;
		color: var(--muted);
		cursor: pointer;
		transition: background-color 0.15s ease, color 0.15s ease;
	}
	.cmp-x:hover {
		background: #eef2f8;
		color: var(--ink);
	}
	.na {
		color: var(--muted);
	}
	@keyframes cmp-fade {
		from {
			opacity: 0;
		}
	}
	@keyframes cmp-pop {
		from {
			opacity: 0;
			transform: translate(-50%, calc(-50% + 12px)) scale(0.98);
		}
	}
</style>
