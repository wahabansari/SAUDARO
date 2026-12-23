<script lang="ts">
	interface Props {
		value: string;
		label?: string;
		error?: string | null;
		disabled?: boolean;
		autofocus?: boolean;
		onComplete?: (code: string) => void;
	}
	let { value = $bindable(), label = '6-digit code', error = null, disabled = false, autofocus = true, onComplete }: Props = $props();
	const id = $props.id();
	let el = $state<HTMLInputElement>();

	$effect(() => {
		if (autofocus) el?.focus();
	});

	function onInput(event: Event) {
		const digits = (event.currentTarget as HTMLInputElement).value.replace(/\D/g, '').slice(0, 6);
		value = digits;
		if (digits.length === 6) onComplete?.(digits);
	}
</script>

<div class="cin" class:bad={!!error}>
	<label for={id}>{label}</label>
	<input
		{id}
		bind:this={el}
		{disabled}
		inputmode="numeric"
		autocomplete="one-time-code"
		pattern="[0-9]*"
		maxlength="6"
		placeholder="000000"
		spellcheck="false"
		aria-invalid={error ? 'true' : undefined}
		aria-describedby={error ? `${id}-e` : undefined}
		{value}
		oninput={onInput}
	/>
	{#if error}<p class="err" id="{id}-e" role="alert">{error}</p>{/if}
</div>

<style>
	.cin {
		display: flex;
		flex-direction: column;
		gap: 6px;
	}
	label {
		font-size: 13px;
		font-weight: 600;
		color: var(--ink);
	}
	input {
		height: 52px;
		border: 1px solid var(--line, #dfe4ee);
		border-radius: 12px;
		padding: 0 16px;
		font: 600 24px var(--f);
		letter-spacing: 0.5em;
		text-align: center;
		background: #fff;
		font-variant-numeric: tabular-nums;
	}
	input:focus-visible {
		outline: 2px solid var(--brand);
		outline-offset: 2px;
		border-color: var(--brand);
	}
	.bad input {
		border-color: #c0362c;
	}
	.err {
		margin: 0;
		font-size: 13px;
		color: #c0362c;
	}
</style>
