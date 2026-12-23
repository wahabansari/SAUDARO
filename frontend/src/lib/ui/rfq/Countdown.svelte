<script lang="ts">
	import { onMount } from 'svelte';
	import Clock from 'phosphor-svelte/lib/Clock';
	import { timeLeft } from '$lib/rfq/format';

	let { until, offset = 0 }: { until: string | null; offset?: number } = $props();
	let now = $state(Date.now() + offset);
	onMount(() => {
		const t = setInterval(() => (now = Date.now() + offset), 15_000);
		return () => clearInterval(t);
	});
	const left = $derived(timeLeft(until, now));
</script>

<span class="rq-cd {left.tone}" title={until ? new Date(until).toLocaleString() : undefined}>
	<Clock size={14} weight="duotone" aria-hidden="true" />
	<span>{left.text}</span>
</span>
