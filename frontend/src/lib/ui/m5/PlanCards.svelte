<script lang="ts">
	import Check from 'phosphor-svelte/lib/Check';
	import Minus from 'phosphor-svelte/lib/Minus';
	import { LIMIT_LABEL, FEATURE_LABEL } from '$lib/m5/format';
	import type { PlanT } from '$lib/m5/types';

	interface Props { plans: PlanT[]; current?: string; requested?: string | null; cta?: { href: string; label: string }; onrequest?: (code: string) => void }
	let { plans, current, requested = null, cta, onrequest }: Props = $props();
	const num = (n: number | null) => (n === null ? 'Unlimited' : String(n));
	const featureOn = (p: PlanT, k: string) => Boolean(p.features[k]);
</script>

<div class="pl-cards">
	{#each plans as p (p.code)}
		<section class="card pl-card" class:pop={p.code === 'pro'} aria-labelledby="pl-{p.code}">
			{#if p.code === 'pro'}<span class="badge">Most chosen</span>{/if}
			<h2 id="pl-{p.code}">{p.name}</h2>
			<div class="price">{Number(p.price_usd_month) === 0 ? 'Free' : `$${Number(p.price_usd_month)}`}{#if Number(p.price_usd_month) > 0}<small> / month</small>{/if}</div>
			<ul>
				{#each Object.keys(LIMIT_LABEL) as k (k)}
					{#if k in p.limits}<li><Check size={16} aria-hidden="true" weight="duotone" /><span><b>{num(p.limits[k])}</b> {LIMIT_LABEL[k]}</span></li>{/if}
				{/each}
				{#each Object.keys(FEATURE_LABEL) as k (k)}
					<li style:opacity={featureOn(p, k) ? 1 : 0.55}>
						{#if featureOn(p, k)}<Check size={16} aria-hidden="true" weight="duotone" /><span>{FEATURE_LABEL[k]}</span>{:else}<Minus size={16} aria-hidden="true" weight="duotone" /><span><span class="sr-only">Not included: </span>{FEATURE_LABEL[k]}</span>{/if}
					</li>
				{/each}
				{#if p.search_boost > 0}<li><Check size={16} aria-hidden="true" weight="duotone" /><span>Higher place in search</span></li>{/if}
			</ul>
			{#if current === p.code}<span class="od-chip b">Your plan</span>
			{:else if p.code === 'starter'}<span class="od-note">Included for every company</span>
			{:else if onrequest}
				<button type="button" class="btn btn-p" disabled={requested === p.code} onclick={() => onrequest(p.code)}>{requested === p.code ? 'Requested' : `Request ${p.name}`}</button>
			{:else if cta}<a class="btn btn-p" href={cta.href}>{cta.label}</a>{/if}
		</section>
	{/each}
</div>
