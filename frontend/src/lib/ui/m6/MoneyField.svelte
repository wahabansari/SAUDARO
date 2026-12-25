<script lang="ts">
	import InfoTip from '$lib/ui/InfoTip.svelte';
	import { filterAmount, filterPercent } from '$lib/m6/money';

	interface Props {
		label: string;
		tip?: string;
		value: string;
		currency?: string;
		currencies?: string[];
		error?: string | null;
		hint?: string;
		suffix?: string;
		placeholder?: string;
		disabled?: boolean;
		percent?: boolean;
		onedit?: () => void;
		oncurrency?: (c: string) => void;
		action?: { label: string; run: () => void } | null;
	}
	let { label, tip, value = $bindable(), currency, currencies = [], error = null, hint, suffix, placeholder, disabled = false, percent = false, onedit, oncurrency, action = null }: Props = $props();
	const id = $props.id();
	const desc = $derived([hint ? `${id}-h` : '', error ? `${id}-e` : ''].filter(Boolean).join(' ') || undefined);
	function input(e: Event & { currentTarget: HTMLInputElement }) {
		const next = percent ? filterPercent(e.currentTarget.value) : filterAmount(e.currentTarget.value);
		value = next;
		e.currentTarget.value = next;
		onedit?.();
	}
</script>

<div class="m6-f" class:off={disabled}>
	<div class="m6-lr"><label for={id}>{label}</label>{#if tip}<InfoTip text={tip} {label} />{/if}</div>
	<div class={currency !== undefined ? 'm6-money' : ''}>
		<div style="position:relative">
			<input {id} class="m6-in" class:bad={error} inputmode="decimal" autocomplete="off" {placeholder} {disabled} {value} oninput={input} aria-invalid={!!error} aria-describedby={desc} style={suffix ? 'padding-right:64px' : ''} />
			{#if suffix}<span class="note" style="position:absolute;right:12px;top:50%;transform:translateY(-50%);pointer-events:none">{suffix}</span>{/if}
		</div>
		{#if currency !== undefined}
			<select class="m6-in" aria-label="{label} currency" value={currency} {disabled} onchange={(e) => oncurrency?.(e.currentTarget.value)}>{#each currencies as c (c)}<option>{c}</option>{/each}</select>
		{/if}
	</div>
	{#if hint}<span id="{id}-h" class="hint">{hint}{#if action}&nbsp;<button type="button" class="btn btn-t btn-sm" style="height:auto;padding:0" onclick={action.run}>{action.label}</button>{/if}</span>{/if}
	{#if error}<span id="{id}-e" class="err">{error}</span>{/if}
</div>
