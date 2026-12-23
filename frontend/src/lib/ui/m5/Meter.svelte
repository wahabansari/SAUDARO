<script lang="ts">
	/** Usage bar: a progress element with the numbers in text, so colour is never the only signal. */
	let { label, used, limit }: { label: string; used: number; limit: number | null } = $props();
	const pct = $derived(limit ? Math.min(100, Math.round((used / limit) * 100)) : 0);
</script>

<div class="pl-meter" class:warn={pct >= 80 && pct < 100} class:full={limit !== null && pct >= 100}>
	<div class="row" style="justify-content:space-between"><span>{label}</span><b class="od-num">{limit === null ? `${used} used, no limit` : `${used} of ${limit} used`}</b></div>
	{#if limit !== null}<progress value={used} max={limit} aria-label={label}>{pct}%</progress>{/if}
</div>
