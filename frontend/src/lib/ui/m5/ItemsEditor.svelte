<script lang="ts">
	import Plus from 'phosphor-svelte/lib/Plus';
	import Trash from 'phosphor-svelte/lib/Trash';
	import { UNITS } from '$lib/m5/format';
	import { formatMoney } from '$lib/orders/format';

	export interface Row { description: string; hs_code: string; quantity: string; unit: string; unit_price: string }
	interface Props { items: Row[]; currency: string; amounts?: string[]; errors?: Record<string, string>; disabled?: boolean; onchange?: () => void }
	let { items = $bindable(), currency, amounts = [], errors = {}, disabled = false, onchange }: Props = $props();
	const MAX = 50;
	let fresh = $state(-1);
	let table = $state<HTMLTableElement>();
	function add() {
		if (items.length >= MAX) return;
		items.push({ description: '', hs_code: '', quantity: '', unit: items.at(-1)?.unit ?? 'MT', unit_price: '' });
		fresh = items.length - 1;
		onchange?.();
		queueMicrotask(() => table?.querySelectorAll<HTMLInputElement>('tbody tr:last-child input')[0]?.focus());
	}
	function remove(i: number) {
		if (items.length <= 1) return;
		items.splice(i, 1);
		onchange?.();
	}
</script>

<table class="iv-items" bind:this={table}>
	<thead><tr><th>Description</th><th>HS code</th><th>Quantity</th><th>Unit</th><th>Unit price ({currency})</th><th class="amt" style="text-align:right">Amount</th><th><span class="sr-only">Remove</span></th></tr></thead>
	<tbody>
		{#each items as it, i (i)}
			<tr class:new={fresh === i}>
				<td style="min-width:200px">
					<div class="inp" class:bad={errors[`items.${i}.description`]}><input aria-label="Description, item {i + 1}" bind:value={it.description} oninput={onchange} maxlength="300" dir="auto" {disabled} /></div>
					{#if errors[`items.${i}.description`]}<span class="err">{errors[`items.${i}.description`]}</span>{/if}
					{#if errors[`items.${i}`]}<span class="err">{errors[`items.${i}`]}</span>{/if}
				</td>
				<td style="width:110px"><div class="inp" class:bad={errors[`items.${i}.hs_code`]}><input aria-label="HS code, item {i + 1}" bind:value={it.hs_code} oninput={onchange} inputmode="numeric" maxlength="10" {disabled} /></div></td>
				<td style="width:100px"><div class="inp" class:bad={errors[`items.${i}.quantity`]}><input aria-label="Quantity, item {i + 1}" bind:value={it.quantity} oninput={onchange} inputmode="decimal" {disabled} /></div></td>
				<td style="width:100px"><div class="inp"><select aria-label="Unit, item {i + 1}" bind:value={it.unit} onchange={onchange} {disabled}>{#each UNITS as u (u)}<option>{u}</option>{/each}</select></div></td>
				<td style="width:120px"><div class="inp" class:bad={errors[`items.${i}.unit_price`]}><input aria-label="Unit price, item {i + 1}" bind:value={it.unit_price} oninput={onchange} inputmode="decimal" {disabled} /></div></td>
				<td class="amt od-num">{amounts[i] ? formatMoney(amounts[i], currency) : ''}</td>
				<td style="width:44px"><button type="button" class="btn btn-t btn-sm" aria-label="Remove item {i + 1}" disabled={disabled || items.length <= 1} onclick={() => remove(i)}><Trash size={16} aria-hidden="true" weight="duotone" /></button></td>
			</tr>
		{/each}
	</tbody>
</table>
<div><button type="button" class="btn btn-o btn-sm" onclick={add} disabled={disabled || items.length >= MAX}><Plus size={14} aria-hidden="true" weight="duotone" /> Add item</button>{#if items.length >= MAX}<span class="od-note"> Up to 50 items.</span>{/if}</div>
