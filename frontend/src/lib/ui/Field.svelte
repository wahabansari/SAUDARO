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

<div class="flex flex-col gap-1.5">
	<label for={id} class="text-[13px] font-semibold text-ink">{label}{#if !required}<span class="font-medium text-muted">&nbsp;(optional)</span>{/if}</label>
	<div class="flex min-h-[38px] items-center gap-2.5 rounded-ant border bg-white px-[11px] transition-[border-color,box-shadow] duration-200 focus-within:shadow-ant-focus {error ? 'border-bad' : 'border-ant-border hover:border-brand focus-within:border-brand'}">
		{#if icon}<span class="grid text-muted" aria-hidden="true">{@render icon()}</span>{/if}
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
			class="min-w-0 flex-1 border-0 bg-transparent py-[5px] text-base text-ink outline-0 placeholder:text-placeholder min-[561px]:text-sm"
		/>
		{#if suffix}<span class="ml-auto grid pl-2.5">{@render suffix()}</span>{/if}
	</div>
	<div class="min-h-[18px]">
		{#if error}
			<p class="flex items-center gap-[5px] text-xs text-bad" id="{id}-err"><WarningCircle size={14} weight="duotone" /> {error}</p>
		{:else if hint}
			<p class="flex items-center gap-[5px] text-xs text-muted" id="{id}-hint">{hint}</p>
		{/if}
	</div>
</div>
