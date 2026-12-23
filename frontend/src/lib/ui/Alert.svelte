<script lang="ts">
	import type { Snippet } from 'svelte';
	import WarningCircle from 'phosphor-svelte/lib/WarningCircle';
	import CheckCircle from 'phosphor-svelte/lib/CheckCircle';
	import Info from 'phosphor-svelte/lib/Info';

	let {
		variant = 'error',
		children
	}: { variant?: 'error' | 'success' | 'info' | 'warning'; children: Snippet } = $props();
</script>

<div class="alert {variant}" role={variant === 'error' ? 'alert' : 'status'}>
	<span class="icon" aria-hidden="true">
		{#if variant === 'success'}<CheckCircle size={20} weight="duotone" />
		{:else if variant === 'error' || variant === 'warning'}<WarningCircle size={20} weight="duotone" />
		{:else}<Info size={20} weight="duotone" />{/if}
	</span>
	<div class="body">{@render children()}</div>
</div>

<style>
	.alert {
		display: flex;
		gap: 10px;
		padding: 12px 14px;
		border-radius: var(--r-lg);
		border: 1px solid;
		font-size: 13.5px;
	}
	.icon {
		flex: none;
		display: grid;
		place-items: center;
	}
	.error {
		background: var(--bad-bg);
		border-color: var(--bad-line);
		color: var(--bad);
	}
	.success {
		background: var(--ok-bg);
		border-color: var(--ok-line);
		color: var(--ok);
	}
	.warning {
		background: var(--warn-bg);
		border-color: var(--warn-line);
		color: var(--warn);
	}
	.info {
		background: var(--tint);
		border-color: var(--tint-l);
		color: var(--navy2);
	}
</style>
