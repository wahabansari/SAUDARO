<script lang="ts">
	import Check from 'phosphor-svelte/lib/Check';
	import type { Milestone } from '$lib/orders/types';
	import { MILESTONES, shortDate } from '$lib/orders/format';

	let { milestones }: { milestones: Milestone[] } = $props();
	const list = $derived([...milestones].sort((a, b) => a.position - b.position));
	function when(m: Milestone): string {
		if (m.done_at) return shortDate(m.done_at);
		if (m.due_at) return m.code === 'shipped' ? `ETD ${shortDate(m.due_at)}` : `Due ${shortDate(m.due_at)}`;
		return '';
	}
	function words(m: Milestone, i: number): string {
		const state = m.status === 'done' ? 'done' : m.status === 'current' ? 'in progress' : m.status === 'skipped' ? 'not needed' : 'later';
		return `Step ${i + 1} of ${list.length}, ${MILESTONES[m.code] ?? m.code}, ${state}${m.code === 'production' && m.progress != null ? `, ${m.progress} percent` : ''}`;
	}
</script>

<ol class="od-track" aria-label="Order progress">
	{#each list as m, i (m.code)}
		<li class={m.status} aria-current={m.status === 'current' ? 'step' : undefined} aria-label={words(m, i)}>
			<span class="dot" aria-hidden="true">{#if m.status === 'done'}<Check size={16} weight="bold" />{:else}{i + 1}{/if}</span>
			<span><b>{MILESTONES[m.code] ?? m.code}</b><small>{when(m)}</small></span>
		</li>
	{/each}
</ol>
