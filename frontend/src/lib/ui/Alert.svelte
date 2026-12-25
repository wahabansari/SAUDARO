<script lang="ts">
	import type { Snippet } from 'svelte';
	import { onMount } from 'svelte';
	import WarningCircle from 'phosphor-svelte/lib/WarningCircle';
	import CheckCircle from 'phosphor-svelte/lib/CheckCircle';
	import Info from 'phosphor-svelte/lib/Info';
	import X from 'phosphor-svelte/lib/X';
	import { stack, NOTICE_TITLE } from '$lib/ui/stack';

	let {
		variant = 'error',
		children
	}: { variant?: 'error' | 'success' | 'info' | 'warning'; children: Snippet } = $props();

	/** Every alert shows in one stack at the top right of the screen, with a close button. */
	const AUTO_MS = 8000;
	let ready = $state(false);
	let shown = $state(true);
	const auto = $derived(variant === 'success' || variant === 'info');
	onMount(() => {
		ready = true;
		if (auto) {
			const t = setTimeout(() => (shown = false), AUTO_MS);
			return () => clearTimeout(t);
		}
	});
</script>

{#if ready && shown}
	<div use:stack class="nt {variant}" role={variant === 'error' ? 'alert' : 'status'}>
		<span class="nt-ic" aria-hidden="true">
			{#if variant === 'success'}<CheckCircle size={22} weight="fill" />
			{:else if variant === 'error' || variant === 'warning'}<WarningCircle size={22} weight="fill" />
			{:else}<Info size={22} weight="fill" />{/if}
		</span>
		<div class="nt-b"><b>{NOTICE_TITLE[variant]}</b><div>{@render children()}</div></div>
		<button type="button" class="nt-x" aria-label="Dismiss" onclick={() => (shown = false)}><X size={14} weight="bold" aria-hidden="true" /></button>
		{#if auto}<i class="nt-t" style="animation-duration:{AUTO_MS}ms"></i>{/if}
	</div>
{/if}
