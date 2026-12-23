<script lang="ts">
	import { slide } from 'svelte/transition';
	import CaretDown from 'phosphor-svelte/lib/CaretDown';
	import Check from 'phosphor-svelte/lib/Check';
	import { CERTS, INCOTERM_GROUPS, cleanNumber, type Filters } from '$lib/market/filters';
	import { countryName } from '$lib/market/format';
	import type { Facets } from '$lib/market/types';

	interface Props {
		value: Filters;
		facets: Facets | null;
		cats: Array<{ slug: string; name: string; count: number; active: boolean; href: string }>;
		catTitle?: string;
		onchange: (next: Filters) => void;
		onclear: () => void;
	}
	let { value, facets, cats, catTitle = 'Category', onchange, onclear }: Props = $props();
	const UNITS = ['kg', 'ton', 'piece', 'box', 'carton', 'pair', 'set'];
	let open = $state<Record<string, boolean>>({ cat: true, price: true, moq: true, inc: true, cert: true, seller: true, lead: true, origin: true });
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

{#snippet head(key: string, title: string)}
	<button type="button" class="hd row sp" aria-expanded={open[key]} onclick={() => (open[key] = !open[key])}>
		<b>{title}</b><span class="muted cvr" class:flip={open[key]}><CaretDown size={16} aria-hidden="true" /></span>
	</button>
{/snippet}
{#snippet box(checked: boolean, label: string, onclick: () => void, n?: number)}
	<label class="chk row sp" style="width:100%">
		<span class="row g10"><input type="checkbox" {checked} onchange={onclick} /><span class="bx"><Check size={12} weight="bold" aria-hidden="true" /></span>{label}</span>
		{#if n !== undefined}<span class="muted xs">{n}</span>{/if}
	</label>
{/snippet}

<div class="row sp" style="padding-bottom:6px"><b style="font:600 16px var(--f)">Filters</b><button type="button" class="lnk sm b6" onclick={onclear}>Clear all</button></div>

{#if cats.length}
	<div class="sect">
		{@render head('cat', catTitle)}
		{#if open.cat}<div class="col g8" transition:slide={{ duration: 200 }}>
			{#each cats as c (c.slug)}
				<a class="row sp" href={c.href} style="color:{c.active ? 'var(--brand)' : 'var(--ink2)'};font-weight:{c.active ? 600 : 400}"><span>{c.name}</span><span class="muted xs">{c.count}</span></a>
			{/each}
		</div>{/if}
	</div>
{/if}

<div class="sect">
	{@render head('price', 'Price (per unit)')}
	{#if open.price}<div class="row g8" transition:slide={{ duration: 200 }}>
		<div class="inp money"><span class="curs"><select aria-label="Currency" value={value.currency || 'USD'} onchange={(e) => set({ currency: field(e) })}>{#each ['USD', 'EUR', 'GBP', 'AED', 'PKR', 'INR', 'CNY', 'JPY'] as c (c)}<option>{c}</option>{/each}</select></span><input type="text" inputmode="decimal" placeholder="Min" aria-label="Lowest price" value={value.price_min} oninput={(e) => later({ price_min: cleanNumber(field(e)) })} onkeydown={(e) => e.key === 'Enter' && set({ price_min: cleanNumber(field(e)) })} /></div>
		<div class="inp money"><input type="text" inputmode="decimal" placeholder="Max" aria-label="Highest price" value={value.price_max} oninput={(e) => later({ price_max: cleanNumber(field(e)) })} onkeydown={(e) => e.key === 'Enter' && set({ price_max: cleanNumber(field(e)) })} /></div>
	</div>{/if}
</div>

<div class="sect">
	{@render head('moq', 'Min. order quantity')}
	{#if open.moq}<div class="row g8" transition:slide={{ duration: 200 }}>
		<div class="inp"><input type="text" inputmode="decimal" placeholder="Up to" aria-label="Largest minimum order" value={value.moq_max} oninput={(e) => later({ moq_max: cleanNumber(field(e)), moq_unit: value.moq_unit || 'ton' })} />
			<span class="sfx"><select aria-label="Unit" value={value.moq_unit || 'ton'} onchange={(e) => set({ moq_unit: field(e) })}>{#each UNITS as u (u)}<option>{u}</option>{/each}</select></span></div>
	</div>{/if}
</div>

<div class="sect">
	{@render head('inc', 'Incoterm')}
	{#if open.inc}<div class="col g10" transition:slide={{ duration: 200 }}>
		{#each INCOTERM_GROUPS as g (g.label)}{@render box(g.codes.every((c) => value.incoterm.includes(c)), g.label, () => toggleList('incoterm', g.codes), facets ? countOf(g.codes) : undefined)}{/each}
	</div>{/if}
</div>

<div class="sect">
	{@render head('cert', 'Certifications')}
	{#if open.cert}<div class="col g10" transition:slide={{ duration: 200 }}>
		{#each CERTS as c (c.code)}{@render box(value.cert.includes(c.code), c.label, () => toggleList('cert', [c.code]), facets ? count(facets.cert, c.code) ?? 0 : undefined)}{/each}
	</div>{/if}
</div>

{#if facets?.origin.length}
	<div class="sect">
		{@render head('origin', 'Origin')}
		{#if open.origin}<div class="col g10" transition:slide={{ duration: 200 }}>
			{#each facets.origin.slice(0, 8) as o (o.value)}{@render box(value.origin.includes(o.value), countryName(o.value), () => toggleList('origin', [o.value]), o.count)}{/each}
		</div>{/if}
	</div>
{/if}

<div class="sect">
	{@render head('seller', 'Seller')}
	{#if open.seller}<div class="col g10" transition:slide={{ duration: 200 }}>
		{@render box(value.verified, 'Verified stores only', () => set({ verified: !value.verified }))}
		{@render box(value.samples, 'Samples available', () => set({ samples: !value.samples }), facets?.samples)}
		{@render box(value.negotiable, 'Negotiable price', () => set({ negotiable: !value.negotiable }), facets?.negotiable)}
		{@render box(value.lc, 'Accepts L/C', () => set({ lc: !value.lc }), facets?.lc)}
	</div>{/if}
</div>

<div class="sect" style="border-bottom:0">
	{@render head('lead', 'Lead time')}
	{#if open.lead}<div class="col g10" transition:slide={{ duration: 200 }}>
		{#each [['', 'Any'], ['15', 'Up to 15 days'], ['30', 'Up to 30 days'], ['45', 'Up to 45 days']] as [v, label] (v)}
			<label class="chk rd"><input type="radio" name="lead-{facets ? 'p' : 'd'}" checked={value.lead_days_max === v} onchange={() => set({ lead_days_max: v })} /><span class="bx"><Check size={12} aria-hidden="true" /></span>{label}</label>
		{/each}
	</div>{/if}
</div>

<style>
	.sect {
		padding: 18px 0;
		border-bottom: 1px solid var(--line);
		display: flex;
		flex-direction: column;
		gap: 10px;
	}
	.hd {
		background: none;
		border: 0;
		padding: 0;
		cursor: pointer;
		width: 100%;
		color: var(--ink);
		font-size: 14px;
	}
	.cvr {
		display: flex;
		transition: transform 180ms var(--ease-std);
	}
	.flip {
		transform: rotate(180deg);
	}
	.lnk {
		background: none;
		border: 0;
		color: var(--brand);
		cursor: pointer;
	}
	.sfx select {
		border: 0;
		background: transparent;
		outline: 0;
		font: inherit;
	}
	@media (prefers-reduced-motion: reduce) {
		.cvr {
			transition: none;
		}
	}
</style>
