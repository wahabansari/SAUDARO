<script lang="ts">
	import type { Snippet } from 'svelte';
	import WarningCircle from 'phosphor-svelte/lib/WarningCircle';

	interface Props {
		label: string;
		name: string;
		value?: string;
		type?: string;
		error?: string | null;
		hint?: string;
		autocomplete?: string;
		placeholder?: string;
		required?: boolean;
		inputmode?: 'text' | 'email' | 'tel' | 'url' | 'numeric';
		enterkeyhint?: 'next' | 'go' | 'done' | 'send';
		maxlength?: number;
		autofocus?: boolean;
		icon?: Snippet;
		suffix?: Snippet;
		onblur?: () => void;
		el?: HTMLInputElement | null;
	}
	let {
		label,
		name,
		value = $bindable(''),
		type = 'text',
		error = null,
		hint,
		autocomplete,
		placeholder,
		required = false,
		inputmode,
		enterkeyhint,
		maxlength,
		icon,
		suffix,
		onblur,
		el = $bindable(null)
	}: Props = $props();
	const id = $props.id();
	const describedBy = $derived(error ? `${id}-err` : hint ? `${id}-hint` : undefined);
</script>

<div class="field">
	<label for={id}>{label}{#if !required}<span class="opt">&nbsp;(optional)</span>{/if}</label>
	<div class="box" class:bad={!!error}>
		{#if icon}<span class="lead" aria-hidden="true">{@render icon()}</span>{/if}
		<input
			{id}
			{name}
			{type}
			{placeholder}
			autocomplete={autocomplete as HTMLInputElement["autocomplete"]}
			{inputmode}
			{enterkeyhint}
			{maxlength}
			bind:value
			bind:this={el}
			aria-invalid={error ? 'true' : undefined}
			aria-describedby={describedBy}
			aria-required={required}
			autocapitalize={type === 'email' ? 'off' : undefined}
			spellcheck={type === 'email' ? false : undefined}
			{onblur}
		/>
		{#if suffix}<span class="tail">{@render suffix()}</span>{/if}
	</div>
	<div class="slot">
		{#if error}
			<p class="err" id="{id}-err"><WarningCircle size={14} weight="duotone" /> {error}</p>
		{:else if hint}
			<p class="hint" id="{id}-hint">{hint}</p>
		{/if}
	</div>
</div>

<style>
	.field {
		display: flex;
		flex-direction: column;
		gap: 6px;
	}
	label {
		font-size: 13px;
		font-weight: 600;
		color: var(--ink);
	}
	.opt {
		font-weight: 500;
		color: var(--muted);
	}
	.box {
		display: flex;
		align-items: center;
		gap: 10px;
		min-height: 44px;
		padding: 0 14px;
		border: 1px solid var(--line2);
		border-radius: var(--r-lg);
		background: transparent;
		transition:
			border-color var(--t-fast) var(--ease-std),
			box-shadow var(--t-fast) var(--ease-std);
	}
	.box:hover {
		border-color: #b9c7de;
	}
	.box:focus-within {
		border-color: var(--brand);
		box-shadow: var(--focus-shadow);
	}
	.box.bad {
		border-color: var(--bad);
	}
	.lead {
		display: grid;
		color: var(--muted);
	}
	.tail {
		display: grid;
		padding-left: 10px;
		margin-left: auto;
	}
	input {
		flex: 1;
		min-width: 0;
		border: 0;
		outline: 0;
		background: none;
		font: inherit;
		font-size: 16px;
		color: var(--ink);
		padding: 10px 0;
	}
	input::placeholder {
		color: var(--placeholder);
	}
	.slot {
		min-height: 18px;
	}
	.err,
	.hint {
		display: flex;
		align-items: center;
		gap: 5px;
		font-size: 12px;
	}
	.err {
		color: var(--bad);
		animation: slide 160ms var(--ease-out);
	}
	.hint {
		color: var(--muted);
	}
	@keyframes slide {
		from {
			opacity: 0;
			transform: translateY(-4px);
		}
	}
	@media (min-width: 561px) {
		input {
			font-size: 14px;
		}
		.box {
			min-height: 40px;
		}
	}
</style>
