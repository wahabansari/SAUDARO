<script lang="ts">
	import { Accordion } from 'bits-ui';
	import CaretDown from 'phosphor-svelte/lib/CaretDown';
	import Check from 'phosphor-svelte/lib/Check';
	import Minus from 'phosphor-svelte/lib/Minus';
	import MagnifyingGlass from 'phosphor-svelte/lib/MagnifyingGlass';
	import CaretRight from 'phosphor-svelte/lib/CaretRight';
	import Bank from 'phosphor-svelte/lib/Bank';
	import ShieldCheck from 'phosphor-svelte/lib/ShieldCheck';
	import Receipt from 'phosphor-svelte/lib/Receipt';
	import Storefront from 'phosphor-svelte/lib/Storefront';
	import Headset from 'phosphor-svelte/lib/Headset';
	import CloudSlash from 'phosphor-svelte/lib/CloudSlash';
	import Meta from '$lib/ui/market/Meta.svelte';
	import Async from '$lib/ui/Async.svelte';
	import PlanCards from '$lib/ui/m5/PlanCards.svelte';
	import { LIMIT_LABEL, FEATURE_LABEL } from '$lib/m5/format';
	import type { PlanT } from '$lib/m5/types';

	let { data } = $props();
	let q = $state('');

	const SERVICES = [
		{ icon: Storefront, title: 'Your own store', text: 'A public page with your products, certificates and shipping record.' },
		{ icon: Receipt, title: 'Quotations and invoices', text: 'Send a formal quotation, turn it into an invoice and keep both in one thread.' },
		{ icon: ShieldCheck, title: 'Verification', text: 'Upload documents once. A badge tells buyers they were reviewed.' },
		{ icon: Headset, title: 'Support', text: 'Every plan has help by message. Pro and Business are answered first.' }
	];
	const FAQ = [
		['How do I pay?', 'Pro and Business are paid by bank transfer. Pick a plan, send the transfer, and we turn the plan on when the money arrives. No card is taken on this site.'],
		['Can I change plan later?', 'Yes. You can move up at any time. A lower plan starts at the end of the period you have paid for.'],
		['What does higher place in search mean?', 'Listings from Pro and Business stores are shown above similar listings from Starter stores. Verification and reviews still count.'],
		['Is Starter really free?', 'Yes. Starter is included for every company and does not expire.']
	];

	function rows(plans: PlanT[]) {
		const out: Array<{ label: string; cells: Array<{ on: boolean; text: string }> }> = [];
		for (const k of Object.keys(LIMIT_LABEL)) {
			if (!plans.some((p) => k in p.limits)) continue;
			out.push({ label: LIMIT_LABEL[k][0].toUpperCase() + LIMIT_LABEL[k].slice(1), cells: plans.map((p) => ({ on: true, text: p.limits[k] === null || p.limits[k] === undefined ? 'Unlimited' : String(p.limits[k]) })) });
		}
		for (const k of Object.keys(FEATURE_LABEL)) out.push({ label: FEATURE_LABEL[k], cells: plans.map((p) => ({ on: Boolean(p.features[k]), text: '' })) });
		out.push({ label: 'Higher place in search', cells: plans.map((p) => ({ on: p.search_boost > 0, text: '' })) });
		return out;
	}
	const shown = (all: ReturnType<typeof rows>) => all.filter((r) => r.label.toLowerCase().includes(q.trim().toLowerCase()));
</script>

<Meta title="Plans and pricing" description="Starter is free. Pro and Business add more listings, quotes, invoices and branding. Paid plans are bought by bank transfer." />

<section class="band pr-band">
	<div class="mesh"><i></i><i></i><i></i></div>
	<div class="wrap">
		<nav class="crumb" aria-label="Breadcrumb"><a href="/">Home</a><CaretRight size={13} aria-hidden="true" /><b>Pricing</b></nav>
		<div class="col g16">
			<h1>Simple plans for every exporter</h1>
			<p class="muted" style="max-width:640px">Start free and move up when you need more listings, quotations or branding. Paid plans are paid by bank transfer, and we turn them on when the money arrives.</p>
			<div class="row g16 wrapf pr-pts">
				<span class="row g8"><Bank size={18} weight="duotone" aria-hidden="true" />Bank transfer, no card</span>
				<span class="row g8"><Check size={18} weight="bold" aria-hidden="true" />Free plan never expires</span>
				<span class="row g8"><ShieldCheck size={18} weight="duotone" aria-hidden="true" />Change plan any time</span>
			</div>
		</div>
	</div>
</section>

<section class="sec" style="padding-top:40px">
	<div class="wrap col g24">
		<Async promise={data.plans} kind="cards" count={3} what="plans" emptyIcon={CloudSlash} emptyTitle="Plans are not available now" emptyText="Please try again in a minute.">
			{#snippet children(plans)}
				<PlanCards {plans} cta={{ href: '/account/plan', label: 'Choose plan' }} />

				<div class="card pr-cmp">
					<div class="row sp wrapf pr-cmp-h">
						<div><h2>Compare what is included</h2><p class="muted sm">Search a limit or feature to see how the plans differ.</p></div>
						<label class="inp pr-q"><MagnifyingGlass size={16} aria-hidden="true" /><input type="search" placeholder="Search features" aria-label="Search features" bind:value={q} /></label>
					</div>
					{#snippet table(list: ReturnType<typeof rows>)}
						{#if list.length === 0}
							<p class="muted pr-none">No feature matches “{q}”.</p>
						{:else}
							<div class="pr-scroll">
								<table class="pr-tbl">
									<thead><tr><th scope="col">Feature</th>{#each plans as p (p.code)}<th scope="col">{p.name}</th>{/each}</tr></thead>
									<tbody>
										{#each list as r (r.label)}
											<tr><th scope="row">{r.label}</th>{#each r.cells as c, i (i)}<td>{#if c.text}{c.text}{:else if c.on}<Check size={16} weight="bold" aria-label="Included" />{:else}<Minus size={16} class="off" aria-label="Not included" />{/if}</td>{/each}</tr>
										{/each}
									</tbody>
								</table>
							</div>
						{/if}
					{/snippet}
					{@render table(shown(rows(plans)))}
				</div>
			{/snippet}
		</Async>

		<div class="pr-svc">
			{#each SERVICES as s (s.title)}
				<div class="pr-s"><span class="pr-ic"><s.icon size={22} weight="duotone" aria-hidden="true" /></span><h3>{s.title}</h3><p class="muted sm">{s.text}</p></div>
			{/each}
		</div>

		<div class="pr-faq">
			<h2>Questions about pricing</h2>
			<Accordion.Root type="single" class="ac-root">
				{#each FAQ as [qq, a] (qq)}
					<Accordion.Item value={qq} class="ac-i">
						<Accordion.Header class="ac-h"><Accordion.Trigger class="ac-t">{qq}<CaretDown size={16} class="ac-c" aria-hidden="true" /></Accordion.Trigger></Accordion.Header>
						<Accordion.Content class="ac-b"><div class="ac-in">{a}</div></Accordion.Content>
					</Accordion.Item>
				{/each}
			</Accordion.Root>
		</div>
	</div>
</section>

<style>
	.pr-pts {
		margin-top: 4px;
		font-size: 14px;
		color: var(--ink2);
	}
	.pr-cmp {
		padding: 0;
		overflow: hidden;
	}
	.pr-cmp-h {
		padding: 22px 24px 16px;
		gap: 16px;
	}
	.pr-cmp-h h2 {
		font-size: 20px;
		margin: 0 0 2px;
	}
	.pr-q {
		width: min(280px, 100%);
		display: flex;
		align-items: center;
		gap: 8px;
		padding: 0 12px;
	}
	.pr-q input {
		flex: 1;
		min-width: 0;
		border: 0;
		outline: 0;
		background: none;
		font: inherit;
		height: 40px;
	}
	.pr-scroll {
		overflow-x: auto;
	}
	.pr-tbl {
		width: 100%;
		border-collapse: collapse;
		min-width: 520px;
	}
	.pr-tbl th,
	.pr-tbl td {
		padding: 12px 24px;
		text-align: left;
		font-size: 14px;
		font-weight: 400;
		border-top: 1px solid var(--line);
	}
	.pr-tbl thead th {
		background: #f6f8fb;
		font-weight: 600;
	}
	.pr-tbl tbody th {
		color: var(--ink2);
		width: 38%;
	}
	.pr-tbl tbody tr {
		transition: background-color 0.15s ease;
	}
	.pr-tbl tbody tr:hover {
		background: #f8fafd;
	}
	.pr-tbl :global(.off) {
		color: #b8c2d4;
	}
	.pr-none {
		padding: 28px 24px;
		text-align: center;
	}
	.pr-svc {
		display: grid;
		grid-template-columns: repeat(4, minmax(0, 1fr));
		gap: 16px;
	}
	.pr-s {
		padding: 22px;
		border: 1px solid var(--line);
		border-radius: 14px;
		background: #fff;
		display: flex;
		flex-direction: column;
		gap: 8px;
		transition: border-color 0.2s ease, transform 0.25s var(--ease-out);
	}
	.pr-s:hover {
		border-color: #c9d6ee;
		transform: translateY(-2px);
	}
	.pr-s h3 {
		font-size: 16px;
		margin: 0;
	}
	.pr-ic {
		display: grid;
		place-items: center;
		width: 42px;
		height: 42px;
		border-radius: 12px;
		background: var(--tint);
		color: var(--brand);
	}
	.pr-faq {
		max-width: 780px;
		width: 100%;
		margin: 16px auto 24px;
	}
	.pr-faq h2 {
		font-size: 24px;
		margin: 0 0 16px;
	}
	@media (max-width: 960px) {
		.pr-svc {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}
	}
	@media (max-width: 560px) {
		.pr-svc {
			grid-template-columns: 1fr;
		}
	}
</style>
