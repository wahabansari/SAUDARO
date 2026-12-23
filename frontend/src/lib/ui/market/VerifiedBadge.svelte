<script lang="ts">
	import SealCheck from 'phosphor-svelte/lib/SealCheck';
	import { LEVEL_NAMES } from '$lib/market/format';
	let { level, large = false }: { level: number; large?: boolean } = $props();
	const tip = $derived(
		level >= 3
			? 'Verified+: documents reviewed and a facility visit or audit report.'
			: level === 2
				? 'Verified: registration, tax number, bank letter and certificates reviewed.'
				: 'Registered: email confirmed and company recorded.'
	);
</script>

{#if level >= 1}
	<a class="tag {level >= 2 ? 'n' : 'b'}" class:lg={large} href="/trust/verification" title={tip}>
		<SealCheck size={large ? 15 : 13} weight="duotone" aria-hidden="true" />{LEVEL_NAMES[level]}
	</a>
{/if}
