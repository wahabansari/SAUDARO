<script lang="ts">
	import Disclosure from '$lib/ui/Disclosure.svelte';
	import { formatMoney } from '$lib/orders/format';
	import { LINE_LABEL, lineNote, warningText, compareText, type LandedState } from '$lib/m6/landed';
	import { dayText } from '$lib/m6/text';
	import type { CalcResult, LineKey } from '$lib/m6/types';

	interface Props {
		result: CalcResult;
		s: LandedState;
		active: { freight: boolean; insurance: boolean; duty: boolean; tax: boolean; local: boolean };
		busy: boolean;
		version: number;
		destination: string;
	}
	let { result, s, active, busy, version, destination }: Props = $props();
	const ORDER: LineKey[] = ['goods', 'freight', 'insurance', 'duty', 'tax', 'local'];
	const rows = $derived(
		ORDER.map((key) => {
			const line = result.lines.find((l) => l.key === key);
			const included = key !== 'goods' && !active[key];
			return { key, line, included };
		}).filter((r) => r.line || r.included)
	);
	/** Bar width only: a share of the total, never shown as text. */
	const width = (amount: string) => {
		const t = Number(result.total);
		return t > 0 ? `${Math.max(2, Math.min(100, (Number(amount) / t) * 100))}%` : '0%';
	};
	const ctx = $derived({ term: s.incoterm, country: result.rates?.country ?? '', checkedOn: result.rates?.checked_on ?? null });
	const cmp = $derived(compareText(result, s.price, s.unit));
</script>

<div class:m6-busy={busy} aria-busy={busy}>
	<div aria-live="polite">
		<p class="note">Total landed cost</p>
		<div class="m6-total">{formatMoney(result.total, result.currency)}</div>
		<p class="muted">{formatMoney(result.per_unit, result.currency)} per {s.unit} delivered to {destination}</p>
	</div>
	{#if result.containers}<p class="note">{result.containers} {result.containers === 1 ? 'container' : 'containers'} needed</p>{/if}
	{#if cmp}<div class="m6-cmp">{cmp}</div>{/if}

	<ul class="m6-lines">
		{#each rows as r (r.key + version)}
			<li class="tint">
				<span>{r.line?.label ?? LINE_LABEL[r.key]}</span>
				{#if r.included}<span class="amt note">Included in the supplier price</span>{:else if r.line}<span class="amt">{formatMoney(r.line.amount, result.currency)}</span>{/if}
				{#if r.line && !r.included}<small>{lineNote({ key: r.key, rate_pct: r.line.rate_pct }, result.customs_value.basis)}</small><i class="m6-bar" style:width={width(r.line.amount)} aria-hidden="true"></i>{/if}
			</li>
		{/each}
		<li class="tot"><span>Total</span><span class="amt">{formatMoney(result.total, result.currency)}</span></li>
	</ul>

	<Disclosure>
		{#snippet head()}How we calculated this{/snippet}
		<p class="note">Customs value ({result.customs_value.basis}): {formatMoney(result.customs_value.amount, result.currency)}. Duty and tax are worked out from this value.</p>
	</Disclosure>

	{#if result.warnings.length}
		<ul class="m6-warns" role="status">{#each result.warnings as w (w)}{@const t = warningText(w, ctx)}{#if t}<li>{t}</li>{/if}{/each}</ul>
	{/if}
	<p class="note">
		{#if result.rates?.checked_on}Duty rates checked {dayText(result.rates.checked_on)}.{/if}
		{#if result.fx.day} Exchange rates of {dayText(result.fx.day)}.{/if}
	</p>
	<p class="note">Estimates only. Duty, tax and freight change. Confirm with your customs agent.</p>
</div>
