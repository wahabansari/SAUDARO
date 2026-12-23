<script lang="ts">
	import Field from './Field.svelte';
	import Lock from 'phosphor-svelte/lib/Lock';
	import Eye from 'phosphor-svelte/lib/Eye';
	import EyeSlash from 'phosphor-svelte/lib/EyeSlash';
	import { passwordScore } from '$lib/schemas/password';

	interface Props {
		label: string;
		name: string;
		value?: string;
		error?: string | null;
		hint?: string;
		placeholder?: string;
		autocomplete: 'current-password' | 'new-password';
		meter?: boolean;
		onblur?: () => void;
		el?: HTMLInputElement | null;
	}
	let {
		label,
		name,
		value = $bindable(''),
		error = null,
		hint,
		placeholder,
		autocomplete,
		meter = false,
		onblur,
		el = $bindable(null)
	}: Props = $props();
	let shown = $state(false);
	const score = $derived(passwordScore(value));
	const labels = ['Too short', 'Weak', 'Fair', 'Good', 'Strong'];
</script>

<div>
	<Field
		{label}
		{name}
		bind:value
		bind:el
		type={shown ? 'text' : 'password'}
		{error}
		{hint}
		{placeholder}
		{autocomplete}
		{onblur}
		required
		enterkeyhint="go"
	>
		{#snippet icon()}<Lock size={20} weight="duotone" />{/snippet}
		{#snippet suffix()}
			<button
				type="button"
				class="eye"
				aria-label={shown ? 'Hide password' : 'Show password'}
				aria-pressed={shown}
				onclick={() => (shown = !shown)}
			>
				{#if shown}<EyeSlash size={20} weight="duotone" />{:else}<Eye size={20} weight="duotone" />{/if}
			</button>
		{/snippet}
	</Field>
	{#if meter && value}
		<div class="meter" aria-live="polite">
			<div class="bars" aria-hidden="true">
				{#each [1, 2, 3, 4] as n (n)}<span class:on={score >= n} data-level={score}></span>{/each}
			</div>
			<span class="word">{labels[score]}</span>
		</div>
	{/if}
</div>

<style>
	.eye {
		display: grid;
		place-items: center;
		width: 44px;
		height: 44px;
		margin: -10px -14px -10px 0;
		border: 0;
		background: none;
		color: var(--muted);
		cursor: pointer;
		border-radius: var(--r-lg);
	}
	@media (hover: hover) {
		.eye:hover {
			color: var(--brand);
		}
	}
	.meter {
		display: flex;
		align-items: center;
		gap: 10px;
		margin-top: -8px;
		margin-bottom: 4px;
	}
	.bars {
		display: flex;
		gap: 4px;
		flex: 1;
	}
	.bars span {
		height: 4px;
		flex: 1;
		border-radius: 4px;
		background: var(--line);
		transition: background-color var(--t-fast) var(--ease-std);
	}
	.bars span.on[data-level='1'] {
		background: var(--bad);
	}
	.bars span.on[data-level='2'] {
		background: #c27a00;
	}
	.bars span.on[data-level='3'],
	.bars span.on[data-level='4'] {
		background: var(--ok);
	}
	.word {
		font-size: 12px;
		color: var(--muted);
		min-width: 56px;
		text-align: right;
	}
</style>
