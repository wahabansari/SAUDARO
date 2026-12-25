<script lang="ts">
	import { onMount } from 'svelte';
	import { page } from '$app/state';
	import CaretRight from 'phosphor-svelte/lib/CaretRight';
	import SealCheck from 'phosphor-svelte/lib/SealCheck';
	import Copy from 'phosphor-svelte/lib/Copy';
	import Handshake from 'phosphor-svelte/lib/Handshake';
	import Truck from 'phosphor-svelte/lib/Truck';
	import Timer from 'phosphor-svelte/lib/Timer';
	import Warning from 'phosphor-svelte/lib/Warning';
	import ArrowsClockwise from 'phosphor-svelte/lib/ArrowsClockwise';
	import ChatCircle from 'phosphor-svelte/lib/ChatCircle';
	import FileText from 'phosphor-svelte/lib/FileText';
	import VerifiedBadge from '$lib/ui/market/VerifiedBadge.svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	import { countryName, percent } from '$lib/market/format';
	import { goto } from '$app/navigation';
	import { gate, toasts } from '$lib/market/state.svelte';

	let { data } = $props();
	const pp = $derived(data.passport);
	const c = $derived(pp.counters);
	const url = $derived(page.url.origin + page.url.pathname);
	let qr = $state('');
	let seen = $state(false);
	let chart: HTMLElement | undefined = $state();
	const max = $derived(Math.max(1, ...pp.deals_per_month.map((m) => m.count)));
	const label = (m: string) => new Date(m + '-01').toLocaleDateString('en-GB', { month: 'short', year: 'numeric' });
	const short = (m: string) => new Date(m + '-01').toLocaleDateString('en-GB', { month: 'short' });
	let tip = $state<{ i: number } | null>(null);

	onMount(() => {
		void import('qrcode').then((m) => m.toDataURL(url, { margin: 1, width: 180 })).then((d) => (qr = d)).catch(() => {});
		if (!chart || matchMedia('(prefers-reduced-motion: reduce)').matches) return void (seen = true);
		const io = new IntersectionObserver(([e]) => {
			if (e?.isIntersecting) {
				seen = true;
				io.disconnect();
			}
		});
		io.observe(chart);
		return () => io.disconnect();
	});
	async function copy() {
		try {
			await navigator.clipboard.writeText(url);
			toasts.push('Link copied');
		} catch {
			toasts.push(url);
		}
	}
	const tiles = $derived([
		[Handshake, 'Deals completed', c.deals_completed !== null ? String(c.deals_completed) : null],
		[Truck, 'On-time shipment', percent(c.on_time_rate as string | null)],
		[Timer, 'Response rate', percent(c.response_rate as string | null)],
		[Warning, 'Dispute rate', percent(c.dispute_rate as string | null)],
		[ArrowsClockwise, 'Repeat buyers', percent(c.repeat_buyer_rate as string | null)]
	] as Array<[typeof Truck, string, string | null]>);
	const RATINGS: Array<[string, string]> = [['quality', 'Quality'], ['as_described', 'As described'], ['communication', 'Communication'], ['shipping', 'Shipping']];
	const hasRatings = $derived(RATINGS.some(([k]) => pp.category_ratings[k] !== null));
	const ask = (what: string, reason: string) => {
		if (!data.signedIn) return gate.show(reason);
		void goto(what === 'Chat' ? `/s/${data.passport.store.slug}#contact` : '/rfqs/new');
	};
	const date = (v: unknown) => new Date(String(v)).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
	const text = (v: unknown) => (v === null || v === undefined || v === '' ? '—' : String(v));
</script>

<Meta title="{pp.store.name} deal passport" description="What {pp.store.name} did, not what it says: completed deals, delivery record, disputes and verification history." />

<section class="band">
	<div class="mesh"><i></i><i></i><i></i></div>
	<div class="wrap">
		<nav class="crumb" aria-label="Breadcrumb"><a href="/">Home</a><CaretRight size={13} aria-hidden="true" /><a href="/stores">Stores</a><CaretRight size={13} aria-hidden="true" /><a href="/s/{pp.store.slug}">{pp.store.name}</a><CaretRight size={13} aria-hidden="true" /><b>Deal passport</b></nav>
		<div class="col g12">
			<div class="row g10 wrapf"><span class="tag b"><SealCheck size={13} weight="duotone" aria-hidden="true" />Deal passport</span><span class="muted sm">No. {pp.passport_number}</span></div>
			<h1>{pp.store.name}</h1>
			<p class="muted" style="font-size:17px;max-width:720px">It shows what the store did, not what it says. Numbers come from completed deals on Saudaro only.</p>
		</div>
	</div>
</section>

<div class="wrap main">
	<div class="col g32" style="min-width:0">
		<section class="tiles" aria-label="Trade record">
			{#each tiles as [Icon, label, value] (label)}
				<div class="card pad col g6"><span class="t-b ic"><Icon size={18} weight="duotone" aria-hidden="true" /></span><div class="stat"><b>{value ?? '—'}</b><span>{label}</span></div>{#if value === null}<span class="xs muted">Not enough deals yet</span>{/if}</div>
			{/each}
		</section>

		<section class="col g12">
			<h2 style="font-size:22px">Deals per month</h2>
			<div class="card pad24" bind:this={chart}>
				{#if pp.deals_per_month.some((m) => m.count > 0)}
					<div class="bars" role="img" aria-label="Deals completed in each of the last 12 months">
						{#each pp.deals_per_month as m, i (m.month)}
							<button type="button" class="col" aria-label="{label(m.month)}: {m.count} deals" onmouseenter={() => (tip = { i })} onmouseleave={() => (tip = null)} onfocus={() => (tip = { i })} onblur={() => (tip = null)}>
								<span class="bar" style="height:{seen ? (m.count / max) * 100 : 0}%;transition-delay:{i * 30}ms"></span>
								<span class="xs muted">{short(m.month)}</span>
								{#if tip?.i === i}<span class="tip">{label(m.month)}: {m.count} {m.count === 1 ? 'deal' : 'deals'}</span>{/if}
							</button>
						{/each}
					</div>
					<table class="sr-only"><caption>Deals per month</caption><tbody>{#each pp.deals_per_month as m (m.month)}<tr><th scope="row">{label(m.month)}</th><td>{m.count}</td></tr>{/each}</tbody></table>
				{:else}<p class="muted">No completed deals in the last 12 months.</p>{/if}
			</div>
		</section>

		{#if pp.empty}
			<section class="card pad24 col g8" style="align-items:flex-start"><h2 style="font-size:20px">This store has no completed deals on Saudaro yet</h2><p class="muted">Trust comes from verification until deals exist. The checks below show what Saudaro has reviewed.</p></section>
		{:else}
			<section class="col g12"><h2 style="font-size:22px">Recent deals</h2>
				<div class="card" style="overflow-x:auto"><table class="tbl"><thead><tr><th>Buyer</th><th>Product</th><th>Value band</th><th>Delivery</th><th>Outcome</th></tr></thead><tbody>
					{#each pp.last_deals as d, i (i)}<tr><td>{d.country ? countryName(String(d.country)) : 'Verified buyer'}</td><td>{text(d.product)}</td><td>{text(d.value_band)}</td><td style="text-transform:capitalize">{text(d.delivery).replace(/_/g, ' ')}</td><td style="text-transform:capitalize">{text(d.outcome).replace(/_/g, ' ')}</td></tr>{/each}
				</tbody></table></div>
			</section>
		{/if}

		{#if hasRatings}
			<section class="col g12"><h2 style="font-size:22px">Reviews from completed deals</h2>
				<div class="card pad24 ratings">{#each RATINGS as [k, l] (k)}<div class="stat"><b>{pp.category_ratings[k] ?? '—'}</b><span>{l}</span></div>{/each}</div>
			</section>
		{/if}

		<section class="col g12"><h2 style="font-size:22px">Verification timeline</h2>
			{#if pp.verification_timeline.length}
				<ol class="timeline">{#each pp.verification_timeline as t, i (i)}<li><span class="dotl"></span><div><b>{Number(t.to) > Number(t.from) ? `Reached Level ${t.to}` : `Level changed to ${t.to}`}</b><div class="muted sm">{date(t.date)}{t.reason ? ` · ${t.reason}` : ''}</div></div></li>{/each}</ol>
			{:else}<p class="muted">No verification steps recorded yet.</p>{/if}
		</section>

		<section class="card pad24 col g10"><h3>How it is calculated</h3>
			<ul class="how"><li>Only deals completed through Saudaro count, and cancelled deals are left out.</li><li>On-time shipment compares the promised and the confirmed delivery date.</li><li>Reviews come only from buyers of completed deals.</li></ul></section>
	</div>

	<aside class="col g16 side">
		<div class="card pad24 col g12">
			<h3>{pp.store.name}</h3><div class="row g8 wrapf"><VerifiedBadge level={pp.store.level} large /></div>
			<div class="row sp sm"><span class="muted">Passport no.</span><b>{pp.passport_number}</b></div>
			<button class="btn btn-o w100" type="button" onclick={() => ask('Chat', 'to chat with this store')}><ChatCircle size={18} weight="duotone" aria-hidden="true" />Chat with store</button>
			<button class="btn btn-p w100" type="button" onclick={() => ask('Sending an RFQ', 'to send an RFQ')}><FileText size={18} weight="duotone" aria-hidden="true" />Send RFQ</button>
			<a class="btn btn-t w100" href="/s/{pp.store.slug}">View store</a>
		</div>
		<div class="card pad24 col g12" style="align-items:center;text-align:center">
			<h3 style="align-self:flex-start">Share</h3>
			{#if qr}<img src={qr} alt="QR code that opens this passport" width="160" height="160" />{/if}
			<div class="row g8" style="width:100%"><span class="inp grow" style="height:38px;overflow:hidden"><span class="xs" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">{url}</span></span><button class="btn btn-o btn-sm" type="button" onclick={copy}><Copy size={14} aria-hidden="true" weight="duotone" />Copy</button></div>
		</div>
	</aside>
</div>

<style>
	.main {
		display: grid;
		grid-template-columns: minmax(0, 1fr) 340px;
		gap: 36px;
		padding-top: 32px;
		padding-bottom: 72px;
		align-items: start;
	}
	.tiles {
		display: grid;
		grid-template-columns: repeat(5, minmax(0, 1fr));
		gap: 12px;
	}
	.ic {
		width: 34px;
		height: 34px;
		border-radius: 10px;
		display: grid;
		place-items: center;
	}
	.bars {
		display: grid;
		grid-template-columns: repeat(12, 1fr);
		gap: 8px;
		height: 180px;
		align-items: end;
	}
	.bars button {
		position: relative;
		height: 100%;
		background: none;
		border: 0;
		padding: 0;
		justify-content: flex-end;
		align-items: center;
		gap: 6px;
		cursor: default;
	}
	.bar {
		width: 100%;
		max-width: 28px;
		min-height: 2px;
		background: linear-gradient(180deg, #7a5af0, var(--brand));
		border-radius: 6px 6px 0 0;
		transition: height 500ms var(--ease-out);
	}
	.tip {
		position: absolute;
		bottom: 100%;
		left: 50%;
		translate: -50% -4px;
		white-space: nowrap;
		background: var(--ink);
		color: #fff;
		font-size: 12px;
		padding: 4px 8px;
		border-radius: 8px;
		z-index: 2;
	}
	.ratings {
		display: grid;
		grid-template-columns: repeat(4, 1fr);
		gap: 16px;
	}
	.timeline {
		list-style: none;
		padding: 0;
		margin: 0;
		display: flex;
		flex-direction: column;
		gap: 16px;
		border-left: 2px solid var(--line);
		margin-left: 6px;
	}
	.timeline li {
		display: flex;
		gap: 14px;
		position: relative;
		padding-left: 18px;
	}
	.dotl {
		position: absolute;
		left: -7px;
		top: 4px;
		width: 12px;
		height: 12px;
		border-radius: 50%;
		background: var(--brand);
		box-shadow: 0 0 0 4px var(--tint);
	}
	.how {
		margin: 0;
		padding-left: 18px;
		color: var(--muted);
		display: flex;
		flex-direction: column;
		gap: 6px;
	}
	.side {
		position: sticky;
		top: 88px;
	}
	@media (max-width: 1024px) {
		.main {
			grid-template-columns: 1fr;
		}
		.tiles {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}
		.side {
			position: static;
		}
	}
	@media (max-width: 640px) {
		.ratings {
			grid-template-columns: repeat(2, 1fr);
		}
	}
	@media (prefers-reduced-motion: reduce) {
		.bar {
			transition: none;
		}
	}
</style>
