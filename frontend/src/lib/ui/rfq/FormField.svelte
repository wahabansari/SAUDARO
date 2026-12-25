<script lang="ts">
	import type { Snippet } from 'svelte';
	import WarningCircle from 'phosphor-svelte/lib/WarningCircle';
	import Info from 'phosphor-svelte/lib/Info';

	interface Props {
		label: string;
		error?: string | null;
		hint?: string;
		help?: string;
		optional?: boolean;
		count?: [number, number];
		children: Snippet<[{ id: string; describedby: string | undefined; invalid: boolean }]>;
	}
	let { label, error = null, hint, help, optional = false, count, children }: Props = $props();
	const id = $props.id();
	let open = $state(false);
	const describedby = $derived(error ? `${id}-e` : hint ? `${id}-h` : undefined);
</script>

<div class="fld" data-field>
	<div class="lbl-row">
		<label class="lbl" for={id}><span>{label}{#if optional}<em>&nbsp;(optional)</em>{/if}</span></label>
		{#if help}
			<button type="button" class="ti" aria-label="What does {label} mean?" aria-expanded={open} onclick={() => (open = !open)}><Info size={16} weight="fill" aria-hidden="true" /></button>
		{/if}
	</div>
	{@render children({ id, describedby, invalid: !!error })}
	{#if help && open}<p class="rq-help">{help}</p>{/if}
	<div class="rq-slot">
		{#if error}
			<p class="err" id="{id}-e"><WarningCircle size={14} weight="duotone" aria-hidden="true" /> {error}</p>
		{:else if hint}
			<p class="hint" id="{id}-h">{hint}</p>
		{/if}
		{#if count}<span class="hint rq-count">{count[0]} / {count[1]}</span>{/if}
	</div>
</div>
