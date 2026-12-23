<script lang="ts">
	import CheckCircle from 'phosphor-svelte/lib/CheckCircle';
	import Clock from 'phosphor-svelte/lib/Clock';
	import PencilSimple from 'phosphor-svelte/lib/PencilSimple';
	import XCircle from 'phosphor-svelte/lib/XCircle';
	import { STATUS } from '$lib/rfq/format';

	let { status }: { status: string } = $props();
	const s = $derived(STATUS[status] ?? { label: status, tone: '' });
</script>

<span class="tag {s.tone}">
	{#if status === 'open' || status === 'accepted' || status === 'awarded'}<CheckCircle size={13} weight="fill" aria-hidden="true" />
	{:else if status === 'draft'}<PencilSimple size={13} weight="bold" aria-hidden="true" />
	{:else if status === 'expired'}<Clock size={13} weight="bold" aria-hidden="true" />
	{:else}<XCircle size={13} weight="bold" aria-hidden="true" />{/if}
	{s.label}
</span>
