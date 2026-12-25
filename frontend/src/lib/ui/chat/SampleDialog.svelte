<script lang="ts">
	import Dialog from '$lib/ui/rfq/Dialog.svelte';
	import FormField from '$lib/ui/rfq/FormField.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import Button from '$lib/ui/Button.svelte';
	import { ApiFail, call, describe, type FieldErrors } from '$lib/rfq/client';
	import { COUNTRY_LIST, CURRENCIES, UNITS } from '$lib/rfq/format';
	import { COURIER } from '$lib/chat/samples';
	import type { SampleT } from '$lib/chat/types';
	import { toasts } from '$lib/market/state.svelte';

	interface Props {
		open: boolean;
		/** Slug of the store the sample is asked from. */
		storeSlug: string | null;
		storeName: string;
		/** Product the conversation is about, used to pick a starting product. */
		hint: string | null;
		onsent: () => void;
	}
	let { open = $bindable(), storeSlug, storeName, hint, onsent }: Props = $props();

	interface Item { id: string; title: string }
	let items = $state<Item[]>([]);
	let loading = $state(false);
	let productId = $state('');
	let type = $state<'free' | 'paid'>('free');
	let qty = $state('1');
	let unit = $state('KG');
	let purpose = $state('');
	let courier = $state('store_arranges_buyer_pays');
	let feeAmount = $state('');
	let feeCurrency = $state('USD');
	let company = $state('');
	let contact = $state('');
	let phone = $state('');
	let address = $state('');
	let city = $state('');
	let country = $state('AE');
	let note = $state('');
	let busy = $state(false);
	let errors = $state<FieldErrors>({});
	let banner = $state<string | null>(null);
	let key = '';

	$effect(() => {
		if (!open) return;
		key = crypto.randomUUID();
		errors = {};
		banner = null;
		if (!storeSlug) return;
		loading = true;
		call<{ items: Item[] }>('GET', `stores/${storeSlug}/products`)
			.then((page) => {
				items = page.items.map((p) => ({ id: p.id, title: p.title }));
				const match = hint ? items.find((p) => p.title.toLowerCase().includes(hint.toLowerCase().split(' ')[0] ?? '')) : null;
				productId = (match ?? items[0])?.id ?? '';
			})
			.catch((e) => (banner = describe(e)))
			.finally(() => (loading = false));
	});

	function check(): FieldErrors {
		const e: FieldErrors = {};
		if (!productId) e['product_id'] = 'Choose a product.';
		if (!(Number(qty) > 0)) e['qty'] = 'Enter a quantity above 0.';
		if (type === 'paid' && !(Number(feeAmount) > 0)) e['fee_amount'] = 'Enter the fee you agree to pay.';
		if (!company.trim()) e['delivery.company'] = 'Enter your company name.';
		if (!contact.trim()) e['delivery.contact'] = 'Enter a contact person.';
		if (!/^\+?[0-9 ()-]{7,24}$/.test(phone.trim())) e['delivery.phone'] = 'Enter a phone number, for example +971 50 123 4567.';
		if (address.trim().length < 5) e['delivery.address'] = 'Enter the full delivery address.';
		if (!city.trim()) e['delivery.city'] = 'Enter a city.';
		return e;
	}
	async function submit() {
		if (busy) return;
		banner = null;
		errors = check();
		if (Object.keys(errors).length) return;
		busy = true;
		try {
			await call<SampleT>('POST', 'samples', {
				product_id: productId, type, qty, unit, test_purpose: purpose || null, courier_mode: courier,
				...(type === 'paid' ? { fee_amount: feeAmount, fee_currency: feeCurrency } : {}),
				delivery: { company, contact, phone, address, city, country }, note: note || null
			}, { 'idempotency-key': key });
			toasts.push('Sample requested');
			open = false;
			onsent();
		} catch (e) {
			if (e instanceof ApiFail) errors = e.fields;
			banner = describe(e);
		} finally {
			busy = false;
		}
	}
</script>

<Dialog bind:open title="Request a sample" {busy} wide>
	<form class="contents" onsubmit={(e) => { e.preventDefault(); void submit(); }} novalidate>
		<div class="body">
			<p class="muted sm">Ask {storeName} for a sample. Your delivery details go only to this store, and only after it accepts.</p>
			{#if banner}<Alert variant="error">{banner}</Alert>{/if}
			<FormField label="Product" error={errors['product_id']}>
				{#snippet children({ id })}<div class="inp sel"><select {id} bind:value={productId} disabled={loading || !items.length}>{#each items as p (p.id)}<option value={p.id}>{p.title}</option>{:else}<option value="">{loading ? 'Loading products' : 'No products found'}</option>{/each}</select></div>{/snippet}
			</FormField>
			<div class="rq-two">
				<FormField label="Quantity" error={errors['qty']}>{#snippet children({ id, invalid })}<div class="inp" class:bad={invalid}><input {id} inputmode="decimal" bind:value={qty} /></div>{/snippet}</FormField>
				<FormField label="Unit">{#snippet children({ id })}<div class="inp sel"><select {id} bind:value={unit}>{#each UNITS as u (u)}<option>{u}</option>{/each}</select></div>{/snippet}</FormField>
				<FormField label="Sample type">{#snippet children({ id })}<div class="inp sel"><select {id} bind:value={type}><option value="free">Free sample</option><option value="paid">Paid sample</option></select></div>{/snippet}</FormField>
				<FormField label="Who arranges delivery">{#snippet children({ id })}<div class="inp sel"><select {id} bind:value={courier}>{#each Object.entries(COURIER) as [k, v] (k)}<option value={k}>{v}</option>{/each}</select></div>{/snippet}</FormField>
				{#if type === 'paid'}
					<FormField label="Fee you will pay" error={errors['fee_amount']}>{#snippet children({ id, invalid })}<div class="inp" class:bad={invalid}><input {id} inputmode="decimal" bind:value={feeAmount} /></div>{/snippet}</FormField>
					<FormField label="Fee currency">{#snippet children({ id })}<div class="inp sel"><select {id} bind:value={feeCurrency}>{#each CURRENCIES as c (c)}<option>{c}</option>{/each}</select></div>{/snippet}</FormField>
				{/if}
			</div>
			<FormField label="What will you test it for" optional count={[purpose.length, 500]}>{#snippet children({ id })}<div class="inp ta"><textarea {id} rows="2" maxlength="500" bind:value={purpose}></textarea></div>{/snippet}</FormField>
			<h3 class="h3">Delivery details</h3>
			<div class="rq-two">
				<FormField label="Company" error={errors['delivery.company']}>{#snippet children({ id, invalid })}<div class="inp" class:bad={invalid}><input {id} bind:value={company} maxlength="140" autocomplete="organization" /></div>{/snippet}</FormField>
				<FormField label="Contact person" error={errors['delivery.contact']}>{#snippet children({ id, invalid })}<div class="inp" class:bad={invalid}><input {id} bind:value={contact} maxlength="100" autocomplete="name" /></div>{/snippet}</FormField>
				<FormField label="Phone" error={errors['delivery.phone']}>{#snippet children({ id, invalid })}<div class="inp" class:bad={invalid}><input {id} type="tel" bind:value={phone} maxlength="24" autocomplete="tel" /></div>{/snippet}</FormField>
				<FormField label="City" error={errors['delivery.city']}>{#snippet children({ id, invalid })}<div class="inp" class:bad={invalid}><input {id} bind:value={city} maxlength="100" autocomplete="address-level2" /></div>{/snippet}</FormField>
				<FormField label="Country">{#snippet children({ id })}<div class="inp sel"><select {id} bind:value={country}>{#each COUNTRY_LIST as c (c.code)}<option value={c.code}>{c.name}</option>{/each}</select></div>{/snippet}</FormField>
			</div>
			<FormField label="Address" error={errors['delivery.address']}>{#snippet children({ id, invalid })}<div class="inp ta" class:bad={invalid}><textarea {id} rows="2" maxlength="300" bind:value={address} autocomplete="street-address"></textarea></div>{/snippet}</FormField>
			<FormField label="Note to the store" optional count={[note.length, 500]}>{#snippet children({ id })}<div class="inp ta"><textarea {id} rows="2" maxlength="500" bind:value={note}></textarea></div>{/snippet}</FormField>
		</div>
		<footer>
			<Button variant="outline" onclick={() => (open = false)} disabled={busy}>Cancel</Button>
			<Button type="submit" loading={busy}>Send request</Button>
		</footer>
	</form>
</Dialog>
