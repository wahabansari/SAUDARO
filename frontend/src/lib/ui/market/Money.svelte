<script lang="ts">
	import { currency } from '$lib/market/state.svelte';
	let { price, unit = null }: { price: { currency: string; min: string | null; max: string | null; on_request: boolean }; unit?: string | null } = $props();
	const fmt = (n: number) =>
		Number.isInteger(n) || n >= 100
			? Math.round(n).toLocaleString('en-US')
			: n.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
	const text = $derived.by(() => {
		if (price.on_request || (price.min === null && price.max === null)) return { label: 'Price on request', converted: false, original: '' };
		const lo = currency.convert(Number(price.min ?? price.max), price.currency);
		const hi = currency.convert(Number(price.max ?? price.min), price.currency);
		const a = fmt(lo.value);
		const b = fmt(hi.value);
		const orig = `${price.currency} ${fmt(Number(price.min ?? price.max))}${price.min !== price.max && price.max ? '–' + fmt(Number(price.max)) : ''}`;
		return { label: `${lo.converted ? 'about ' : ''}${lo.code} ${a === b ? a : `${a}–${b}`}`, converted: lo.converted, original: orig };
	});
</script>

<span title={text.converted ? `Seller price: ${text.original}${unit ? ' per ' + unit : ''}` : undefined}>{text.label}</span>{#if unit && text.label !== 'Price on request'}<small>&nbsp;/ {unit}</small>{/if}
