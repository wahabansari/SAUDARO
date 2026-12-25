<script lang="ts">
	import ArrowSquareOut from 'phosphor-svelte/lib/ArrowSquareOut';
	import { safeHref } from '$lib/m6/text';
	import type { Inline } from '$lib/m6/types';

	let { parts }: { parts: Inline[] } = $props();
</script>

{#each parts as p, i (i)}{#if p.type === 'link'}{@const href = safeHref(p.href)}{#if href}<a {href} target={p.external ? '_blank' : undefined} rel={p.external ? 'noopener noreferrer' : undefined}>{p.text}{#if p.external}<ArrowSquareOut size={12} aria-hidden="true" weight="duotone" />{/if}</a>{:else}{p.text}{/if}{:else if p.strong}<strong>{p.text}</strong>{:else if p.em}<em>{p.text}</em>{:else}{p.text}{/if}{/each}
