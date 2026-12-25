<script lang="ts">
	import { invalidateAll } from '$app/navigation';
	import { onDestroy } from 'svelte';
	import FormField from '$lib/ui/rfq/FormField.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import Button from '$lib/ui/Button.svelte';
	import { ApiFail, call, describe, type FieldErrors } from '$lib/rfq/client';
	import { COUNTRY_LIST } from '$lib/rfq/format';
	import { toasts } from '$lib/market/state.svelte';

	let { data } = $props();
	const c = $derived(data.company);
	const canEdit = $derived(['owner', 'admin'].includes(data.me.role ?? ''));
	let legal = $state('');
	let kind = $state('both');
	let country = $state('AE');
	let city = $state('');
	let address = $state('');
	let website = $state('');
	let reg = $state('');
	let tax = $state('');
	let busy = $state(false);
	let errors = $state<FieldErrors>({});
	let banner = $state<string | null>(null);
	$effect(() => {
		if (!c) return;
		legal = c.legal_name; kind = c.kind; country = c.country; city = c.city ?? ''; address = c.address ?? '';
		website = c.website ?? ''; reg = ''; tax = '';
	});

	// Reveal the full numbers for 30 seconds, then hide them again.
	let shown = $state<{ registration_no: string | null; tax_no: string | null } | null>(null);
	let hideTimer: ReturnType<typeof setTimeout> | undefined;
	let revealBusy = $state(false);
	async function reveal() {
		revealBusy = true;
		try {
			shown = await call('POST', 'company/reveal-numbers');
			clearTimeout(hideTimer);
			hideTimer = setTimeout(() => (shown = null), 30_000);
		} catch (e) {
			toasts.push(describe(e));
		} finally {
			revealBusy = false;
		}
	}
	onDestroy(() => clearTimeout(hideTimer));

	async function save() {
		if (busy || !c) return;
		errors = {};
		banner = null;
		if (legal.trim().length < 2) return void (errors = { legal_name: 'Enter the legal company name.' });
		busy = true;
		try {
			await call('PUT', 'company', {
				legal_name: legal.trim(), kind, country, city: city.trim() || null, address: address.trim() || null,
				website: website.trim() || null, ...(reg.trim() ? { registration_no: reg.trim() } : {}), ...(tax.trim() ? { tax_no: tax.trim() } : {})
			});
			toasts.push('Company saved');
			shown = null;
			await invalidateAll();
		} catch (e) {
			if (e instanceof ApiFail) errors = e.fields;
			banner = describe(e);
		} finally {
			busy = false;
		}
	}
</script>

{#if !c}
	<Alert variant="info">You are not part of a company yet.</Alert>
{:else}
	<section class="card ac-card">
		<div class="row g8" style="justify-content:space-between"><h2>Company details</h2><span class="chip {c.status === 'active' ? 'ok' : ''}">{c.status}</span></div>
		{#if !canEdit}<Alert variant="info">Only owners and admins can change company details.</Alert>{/if}
		<form class="col" style="gap:16px" onsubmit={(e) => { e.preventDefault(); void save(); }} novalidate>
			{#if banner}<Alert variant="error">{banner}</Alert>{/if}
			<FormField label="Legal name" error={errors.legal_name}>{#snippet children({ id, invalid })}<div class="inp" class:bad={invalid}><input {id} bind:value={legal} maxlength="140" readonly={!canEdit} /></div>{/snippet}</FormField>
			<div class="rq-two">
				<FormField label="Business type" error={errors.kind}>{#snippet children({ id })}<div class="inp sel"><select {id} bind:value={kind} disabled={!canEdit}><option value="importer">Importer</option><option value="exporter">Exporter</option><option value="both">Importer and exporter</option></select></div>{/snippet}</FormField>
				<FormField label="Country" error={errors.country}>{#snippet children({ id })}<div class="inp sel"><select {id} bind:value={country} disabled={!canEdit}>{#each COUNTRY_LIST as k (k.code)}<option value={k.code}>{k.name}</option>{/each}</select></div>{/snippet}</FormField>
				<FormField label="City" optional error={errors.city}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={city} maxlength="100" readonly={!canEdit} /></div>{/snippet}</FormField>
				<FormField label="Website" optional error={errors.website}>{#snippet children({ id })}<div class="inp"><input {id} type="url" bind:value={website} placeholder="https://" readonly={!canEdit} /></div>{/snippet}</FormField>
			</div>
			<FormField label="Address" optional error={errors.address}>{#snippet children({ id })}<div class="inp ta"><textarea {id} rows="2" bind:value={address} maxlength="300" readonly={!canEdit}></textarea></div>{/snippet}</FormField>
			<div class="rq-two">
				<FormField label="Registration number" optional error={errors.registration_no} hint={c.registration_no_masked ? `On file: ${shown ? (shown.registration_no ?? '') : c.registration_no_masked}` : undefined}>
					{#snippet children({ id })}<div class="inp"><input {id} bind:value={reg} placeholder={c.registration_no_masked ? 'Leave empty to keep' : ''} readonly={!canEdit} autocomplete="off" /></div>{/snippet}
				</FormField>
				<FormField label="Tax number" optional error={errors.tax_no} hint={c.tax_no_masked ? `On file: ${shown ? (shown.tax_no ?? '') : c.tax_no_masked}` : undefined}>
					{#snippet children({ id })}<div class="inp"><input {id} bind:value={tax} placeholder={c.tax_no_masked ? 'Leave empty to keep' : ''} readonly={!canEdit} autocomplete="off" /></div>{/snippet}
				</FormField>
			</div>
			{#if canEdit}
				<div class="row g8" style="justify-content:space-between;flex-wrap:wrap">
					<Button variant="outline" onclick={reveal} loading={revealBusy} disabled={!c.registration_no_masked && !c.tax_no_masked}>{shown ? 'Visible for 30 seconds' : 'Reveal numbers'}</Button>
					<Button type="submit" loading={busy}>Save company</Button>
				</div>
			{/if}
		</form>
	</section>
{/if}
