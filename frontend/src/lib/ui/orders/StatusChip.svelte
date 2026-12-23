<script lang="ts">
	import CheckCircle from 'phosphor-svelte/lib/CheckCircle';
	import Clock from 'phosphor-svelte/lib/Clock';
	import Lock from 'phosphor-svelte/lib/Lock';
	import PauseCircle from 'phosphor-svelte/lib/PauseCircle';
	import WarningCircle from 'phosphor-svelte/lib/WarningCircle';
	import ArrowRight from 'phosphor-svelte/lib/ArrowRight';
	import { ORDER_STATUS, STEP_STATUS, DOC_STATUS, DISPUTE_STATUS, REFUND_STATUS, type Tone } from '$lib/orders/format';

	let { kind, status, label }: { kind: 'order' | 'step' | 'doc' | 'dispute' | 'refund'; status: string; label?: string } = $props();
	const maps = { order: ORDER_STATUS, step: STEP_STATUS, doc: DOC_STATUS, dispute: DISPUTE_STATUS, refund: REFUND_STATUS };
	const info = $derived<[string, Tone]>(maps[kind][status] ?? [status.replace(/_/g, ' '), '']);
</script>

<span class="od-chip {info[1]}">
	{#if info[1] === 'n'}<CheckCircle size={14} weight="fill" aria-hidden="true" />
	{:else if status === 'locked'}<Lock size={14} weight="bold" aria-hidden="true" />
	{:else if status === 'on_hold'}<PauseCircle size={14} weight="fill" aria-hidden="true" />
	{:else if info[1] === 'bad'}<WarningCircle size={14} weight="fill" aria-hidden="true" />
	{:else if info[1] === 'w'}<ArrowRight size={14} weight="bold" aria-hidden="true" />
	{:else}<Clock size={14} weight="bold" aria-hidden="true" />{/if}
	{label ?? info[0]}
</span>
