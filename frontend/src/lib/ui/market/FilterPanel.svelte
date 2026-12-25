<script lang="ts">
	import { Accordion } from 'bits-ui';
	import Select from '$lib/ui/Select.svelte';
	import CaretDown from 'phosphor-svelte/lib/CaretDown';
	import Check from 'phosphor-svelte/lib/Check';
	import { CERTS, INCOTERM_GROUPS, cleanNumber, type Filters } from '$lib/market/filters';
	import { countryName } from '$lib/market/format';
	import type { Facets } from '$lib/market/types';
	import type { Snippet } from 'svelte';

	interface Props {
		value: Filters;
		facets: Facets | null;
		cats: Array<{ slug: string; name: string; count: number; active: boolean; href: string }>;
		catTitle?: string;
		onchange: (next: Filters) => void;
		onclear: () => void;
	}
	let { value, facets, cats, catTitle = 'Category', onchange, onclear }: Props = $props();
	const UNITS: Array<[string, string]> = ['kg', 'ton', 'piece', 'box', 'carton', 'pair', 'set'].map((u) => [u, u]);
	const CURRENCIES: Array<[string, string]> = ['USD', 'EUR', 'GBP', 'AED', 'PKR', 'INR', 'CNY', 'JPY'].map((c) => [c, c]);
	let open = $state<string[]>(['cat', 'price', 'moq', 'inc', 'cert', 'seller', 'lead', 'origin']);
	const set = (patch: Partial<Filters>) => onchange({ ...value, ...patch });
	const toggleList = (key: 'incoterm' | 'cert' | 'origin', codes: string[]) => {
		const has = codes.every((c) => value[key].includes(c));
		set({ [key]: has ? value[key].filter((x) => !codes.includes(x)) : [...new Set([...value[key], ...codes])] } as Partial<Filters>);
	};
	let timer: ReturnType<typeof setTimeout>;
	const later = (patch: Partial<Filters>) => {
		clearTimeout(timer);
		timer = setTimeout(() => set(patch), 500);
	};
	const count = (list: Array<{ value: string | number; count: number }> | undefined, v: string) => list?.find((x) => String(x.value) === v)?.count;
	const countOf = (codes: string[]) => codes.reduce((n, c) => n + (count(facets?.incoterm, c) ?? 0), 0);
	const field = (e: Event) => (e.currentTarget as HTMLInputElement).value;
</script>

{#snippet box(checked: boolean, label: string, onclick: () => void, n?: number)}
	<label class="chk row sp" style="width:100%">
		<span class="row g10"><input type="checkbox" {checked} onchange={onclick} /><span class="bx"><Check size={12} weight="bold" aria-hidden="true" /></span>{label}</span>
		{#if n !== undefined}<span class="muted xs">{n}</span>{/if}
	</label>
{/snippet}

<div class="row sp" style="padding-bottom:6px"><b style="font:600 16px var(--f)">Filters</b><button type="button" class="lnk sm b6" onclick={onclear}>Clear all</button></div>

{#snippet section(key: string, title: string, body: Snippet)}
	<Accordion.Item value={key} class="ac-i">
		<Accordion.Header class="ac-h">
			<Accordion.Trigger class="ac-t"><b>{title}</b><CaretDown size={16} class="ac-c" aria-hidden="true" /></Accordion.Trigger>
		</Accordion.Header>
		<Accordion.Content class="ac-b"><div class="ac-in">{@render body()}</div></Accordion.Content>
	</Accordion.Item>
{/snippet}

		{#snippet catBody()}
			<div class="col g8">
				{#each cats as c (c.slug)}
					<a class="row sp" href={c.href} style="color:{c.active ? 'var(--brand)' : 'var(--ink2)'};font-weight:{c.active ? 600 : 400}"><span>{c.name}</span><span class="muted xs">{c.count}</span></a>
				{/each}
			</div>
		{/snippet}
	{#snippet priceBody()}
		<div class="col g10">
			<Select label="Currency" value={value.currency || 'USD'} options={CURRENCIES} onchange={(v) => set({ currency: v })} fill />
			<div class="pr">
				<label class="inp"><span class="sr-only">Lowest price</span><input type="text" inputmode="decimal" placeholder="Min" value={value.price_min} oninput={(e) => later({ price_min: cleanNumber(field(e)) })} onkeydown={(e) => e.key === 'Enter' && set({ price_min: cleanNumber(field(e)) })} /></label>
				<span class="muted" aria-hidden="true">to</span>
				<label class="inp"><span class="sr-only">Highest price</span><input type="text" inputmode="decimal" placeholder="Max" value={value.price_max} oninput={(e) => later({ price_max: cleanNumber(field(e)) })} onkeydown={(e) => e.key === 'Enter' && set({ price_max: cleanNumber(field(e)) })} /></label>
			</div>
		</div>
	{/snippet}
	{#snippet moqBody()}
		<div class="pr">
			<label class="inp"><span class="sr-only">Largest minimum order</span><input type="text" inputmode="decimal" placeholder="Up to" value={value.moq_max} oninput={(e) => later({ moq_max: cleanNumber(field(e)), moq_unit: value.moq_unit || 'ton' })} /></label>
			<Select label="Unit" value={value.moq_unit || 'ton'} options={UNITS} onchange={(v) => set({ moq_unit: v })} width="112px" />
		</div>
	{/snippet}
	{#snippet incBody()}
		<div class="col g10">{#each INCOTERM_GROUPS as g (g.label)}{@render box(g.codes.every((c) => value.incoterm.includes(c)), g.label, () => toggleList('incoterm', g.codes), facets ? countOf(g.codes) : undefined)}{/each}</div>
	{/snippet}
	{#snippet certBody()}
		<div class="col g10">{#each CERTS as c (c.code)}{@render box(value.cert.includes(c.code), c.label, () => toggleList('cert', [c.code]), facets ? count(facets.cert, c.code) ?? 0 : undefined)}{/each}</div>
	{/snippet}
		{#snippet originBody()}
			<div class="col g10">{#each (facets?.origin ?? []).slice(0, 8) as o (o.value)}{@render box(value.origin.includes(o.value), countryName(o.value), () => toggleList('origin', [o.value]), o.count)}{/each}</div>
		{/snippet}
	{#snippet sellerBody()}
		<div class="col g10">
			{@render box(value.verified, 'Verified stores only', () => set({ verified: !value.verified }))}
			{@render box(value.samples, 'Samples available', () => set({ samples: !value.samples }), facets?.samples)}
			{@render box(value.negotiable, 'Negotiable price', () => set({ negotiable: !value.negotiable }), facets?.negotiable)}
			{@render box(value.lc, 'Accepts L/C', () => set({ lc: !value.lc }), facets?.lc)}
		</div>
	{/snippet}
	{#snippet leadBody()}
		<div class="col g10">
			{#each [['', 'Any'], ['15', 'Up to 15 days'], ['30', 'Up to 30 days'], ['45', 'Up to 45 days']] as [v, label] (v)}
				<label class="chk rd"><input type="radio" name="lead-{facets ? 'p' : 'd'}" checked={value.lead_days_max === v} onchange={() => set({ lead_days_max: v })} /><span class="bx"><Check size={12} aria-hidden="true" weight="duotone" /></span>{label}</label>
			{/each}
		</div>
	{/snippet}

<Accordion.Root type="multiple" bind:value={open} class="ac-root">
	{#if cats.length}
		{@render section('cat', catTitle, catBody)}
	{/if}

	{@render section('price', 'Price (per unit)', priceBody)}

	{@render section('moq', 'Min. order quantity', moqBody)}

	{@render section('inc', 'Incoterm', incBody)}

	{@render section('cert', 'Certifications', certBody)}

	{#if facets?.origin.length}
		{@render section('origin', 'Origin', originBody)}
	{/if}

	{@render section('seller', 'Seller', sellerBody)}

	{@render section('lead', 'Lead time', leadBody)}
</Accordion.Root>

<style>
	.lnk {
		background: none;
		border: 0;
		color: var(--brand);
		cursor: pointer;
	}
	.pr {
		display: flex;
		align-items: center;
		gap: 8px;
	}
	.pr .inp {
		flex: 1;
		min-width: 0;
	}
</style>
