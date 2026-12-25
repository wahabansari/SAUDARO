<script lang="ts">
	import type { Snippet } from 'svelte';
	import Spinner from 'phosphor-svelte/lib/Spinner';

	interface Props {
		variant?: 'primary' | 'outline' | 'ghost' | 'text';
		size?: 'sm' | 'md' | 'lg';
		type?: 'button' | 'submit';
		loading?: boolean;
		disabled?: boolean;
		full?: boolean;
		href?: string;
		onclick?: (event: MouseEvent) => void;
		children: Snippet;
	}
	let {
		variant = 'primary',
		size = 'md',
		type = 'button',
		loading = false,
		disabled = false,
		full = false,
		href,
		onclick,
		children
	}: Props = $props();
</script>

{#if href}
	<a class="btn {variant} {size}" class:full {href}>{@render children()}</a>
{:else}
	<button
		class="btn {variant} {size}"
		class:full
		class:loading
		{type}
		disabled={disabled}
		aria-disabled={loading || disabled}
		onclick={(e) => {
			if (loading) {
				e.preventDefault();
				return;
			}
			onclick?.(e);
		}}
	>
		<span class="label">{@render children()}</span>
		{#if loading}<span class="spin" aria-hidden="true"><Spinner size={20} weight="duotone" /></span>{/if}
	</button>
{/if}

<style>
	.btn {
		position: relative;
		display: inline-flex;
		align-items: center;
		justify-content: center;
		gap: 8px;
		height: 40px;
		padding: 0 18px;
		border-radius: var(--r-pill);
		border: 1px solid transparent;
		font-size: 14px;
		font-weight: 600;
		cursor: pointer;
		text-decoration: none;
		transition:
			background-color var(--t-fast) var(--ease-std),
			border-color var(--t-fast) var(--ease-std),
			color var(--t-fast) var(--ease-std),
			box-shadow var(--t-fast) var(--ease-std);
		min-width: 44px;
	}
	.btn:hover {
		text-decoration: none;
	}
	.lg {
		height: 48px;
		padding: 0 26px;
		font-size: 15px;
	}
	.sm {
		height: 32px;
		padding: 0 14px;
		font-size: 13px;
	}
	.full {
		width: 100%;
	}
	.primary {
		background: var(--brand);
		color: #fff;
	}
	.outline {
		background: var(--s0);
		color: var(--ink);
		border-color: var(--line2);
	}
	.ghost {
		background: var(--s2);
		color: var(--ink);
	}
	.text {
		background: none;
		color: var(--brand);
		padding: 0 8px;
	}
	@media (hover: hover) {
		.btn:hover:not(:disabled) {
			box-shadow: var(--focus-shadow);
		}
		.primary:hover:not(:disabled) {
			background: var(--brand-h);
		}
		.outline:hover:not(:disabled) {
			border-color: var(--brand);
			color: var(--brand);
		}
		.ghost:hover:not(:disabled) {
			background: var(--tint-l);
		}
	}
	.btn:disabled {
		opacity: 0.55;
		cursor: not-allowed;
	}
	.loading .label {
		visibility: hidden;
	}
	.spin {
		position: absolute;
		display: grid;
		place-items: center;
		animation: turn 0.8s linear infinite;
	}
	@keyframes turn {
		to {
			transform: rotate(360deg);
		}
	}
	@media (max-width: 559px) {
		.btn {
			height: 44px;
		}
	}
</style>
