<script lang="ts">
	import Field from '$lib/ui/rfq/FormField.svelte';
	import { CURRENCIES, COUNTRY_LIST } from '$lib/rfq/format';

	export interface BankInput { holder: string; bank: string; account: string; swift: string; currency: string; country: string }
	let { form = $bindable(), errors = {}, verified }: { form: BankInput; errors?: Record<string, string>; verified?: string } = $props();
</script>

<div class="col" style="gap:14px" data-lpignore="true">
	<Field label="Account holder" hint={verified ? `Must equal your verified company name: ${verified}` : 'Must equal your verified company name'} error={errors['details.holder'] ?? errors.holder}>
		{#snippet children({ id, describedby, invalid })}<div class="inp" class:bad={invalid}><input {id} bind:value={form.holder} maxlength="140" autocomplete="off" data-lpignore="true" aria-describedby={describedby} /></div>{/snippet}
	</Field>
	<Field label="Bank name" error={errors['details.bank'] ?? errors.bank}>
		{#snippet children({ id, invalid })}<div class="inp" class:bad={invalid}><input {id} bind:value={form.bank} maxlength="140" autocomplete="off" data-lpignore="true" /></div>{/snippet}
	</Field>
	<Field label="IBAN or account number" error={errors['details.account'] ?? errors.account}>
		{#snippet children({ id, invalid })}<div class="inp" class:bad={invalid}><input {id} class="od-mono" bind:value={form.account} maxlength="40" autocomplete="off" spellcheck="false" data-lpignore="true" /></div>{/snippet}
	</Field>
	<div class="od-two">
		<Field label="SWIFT or BIC" error={errors['details.swift'] ?? errors.swift}>
			{#snippet children({ id, invalid })}<div class="inp" class:bad={invalid}><input {id} class="od-mono" bind:value={form.swift} maxlength="11" autocomplete="off" data-lpignore="true" /></div>{/snippet}
		</Field>
		<Field label="Account currency" error={errors['details.currency'] ?? errors.currency}>
			{#snippet children({ id })}<div class="inp"><select {id} bind:value={form.currency}>{#each CURRENCIES as c (c)}<option value={c}>{c}</option>{/each}</select></div>{/snippet}
		</Field>
	</div>
	<Field label="Bank country" error={errors['details.country'] ?? errors.country}>
		{#snippet children({ id })}<div class="inp"><select {id} bind:value={form.country}><option value="">Choose a country</option>{#each COUNTRY_LIST as c (c.code)}<option value={c.code}>{c.name}</option>{/each}</select></div>{/snippet}
	</Field>
</div>
