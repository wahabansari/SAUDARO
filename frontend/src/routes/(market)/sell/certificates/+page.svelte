<script lang="ts">
	import StateMessage from '$lib/ui/StateMessage.svelte';
	import Certificate from 'phosphor-svelte/lib/Certificate';
	import { invalidateAll } from '$app/navigation';
	import FormField from '$lib/ui/rfq/FormField.svelte';
	import Dialog from '$lib/ui/rfq/Dialog.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import Button from '$lib/ui/Button.svelte';
	import { ApiFail, describe, upload, call, type FieldErrors } from '$lib/rfq/client';
	import { CERTS, fmtDate } from '$lib/rfq/format';
	import { toasts } from '$lib/market/state.svelte';

	let { data } = $props();
	const canEdit = $derived(['owner', 'admin', 'sales'].includes(data.role ?? ''));
	let open = $state(false);
	let type = $state('halal');
	let number = $state('');
	let issuer = $state('');
	let from = $state('');
	let to = $state('');
	let file = $state<File | null>(null);
	let busy = $state(false);
	let errors = $state<FieldErrors>({});
	let banner = $state<string | null>(null);
	const tone = (s: string) => (s === 'accepted' ? 'ok' : s === 'rejected' ? 'bad' : '');

	async function add() {
		if (busy) return;
		errors = {};
		banner = null;
		if (number.trim().length < 2) return void (errors = { number: 'Enter the certificate number.' });
		if (issuer.trim().length < 2) return void (errors = { issuer: 'Enter who issued it.' });
		if (!from || !to) return void (errors = { valid_to: 'Enter both dates.' });
		if (!file) return void (errors = { file: 'Choose the certificate file (PDF or image, up to 10 MB).' });
		busy = true;
		try {
			await upload('store/certificates', file, { type, number: number.trim(), issuer: issuer.trim(), valid_from: from, valid_to: to });
			open = false;
			number = issuer = from = to = '';
			file = null;
			toasts.push('Certificate uploaded. We will check it shortly.');
			await invalidateAll();
		} catch (e) {
			if (e instanceof ApiFail) errors = e.fields;
			banner = describe(e);
		} finally {
			busy = false;
		}
	}
	async function remove(id: string) {
		try {
			await call('DELETE', `store/certificates/${id}`);
			toasts.push('Certificate removed');
			await invalidateAll();
		} catch (e) {
			toasts.push(describe(e));
		}
	}
</script>

<section class="card ac-card">
	<div class="row g8" style="justify-content:space-between"><h2>Certificates</h2>{#if canEdit}<Button onclick={() => { open = true; errors = {}; banner = null; }}>Add certificate</Button>{/if}</div>
	{#if !data.certs.length}<StateMessage icon={Certificate} title="No certificates yet" text="Buyers filter by Halal, HACCP and ISO, so add the ones you hold." />{:else}
		<div style="overflow-x:auto"><table class="ac-tbl">
			<thead><tr><th>Type</th><th>Number</th><th>Issuer</th><th>Valid</th><th>Status</th><th></th></tr></thead>
			<tbody>{#each data.certs as c (c.id)}
				<tr><td>{CERTS.find((x) => x[0] === c.type)?.[1] ?? c.type}</td><td>{c.number}</td><td>{c.issuer}</td><td>{fmtDate(c.valid_from)} to {fmtDate(c.valid_to)}</td><td><span class="chip {tone(c.status)}">{c.status}</span></td>
				<td style="text-align:right">{#if canEdit}<button type="button" class="btn btn-t sm" onclick={() => void remove(c.id)}>Remove</button>{/if}</td></tr>
			{/each}</tbody>
		</table></div>
	{/if}
</section>

<Dialog bind:open title="Add a certificate" {busy}>
	<form class="contents" onsubmit={(e) => { e.preventDefault(); void add(); }} novalidate>
		<div class="body">
			{#if banner}<Alert variant="error">{banner}</Alert>{/if}
			<FormField label="Type">{#snippet children({ id })}<div class="inp sel"><select {id} bind:value={type}>{#each CERTS as [v, l] (v)}<option value={v}>{l}</option>{/each}<option value="other">Other</option></select></div>{/snippet}</FormField>
			<FormField label="Certificate number" error={errors.number}>{#snippet children({ id, invalid })}<div class="inp" class:bad={invalid}><input {id} bind:value={number} maxlength="80" /></div>{/snippet}</FormField>
			<FormField label="Issued by" error={errors.issuer}>{#snippet children({ id, invalid })}<div class="inp" class:bad={invalid}><input {id} bind:value={issuer} maxlength="120" /></div>{/snippet}</FormField>
			<div class="rq-two">
				<FormField label="Valid from" error={errors.valid_from}>{#snippet children({ id })}<div class="inp"><input {id} type="date" bind:value={from} /></div>{/snippet}</FormField>
				<FormField label="Valid until" error={errors.valid_to}>{#snippet children({ id })}<div class="inp"><input {id} type="date" bind:value={to} /></div>{/snippet}</FormField>
			</div>
			<FormField label="File" error={errors.file} hint="PDF, PNG or JPG up to 10 MB.">{#snippet children({ id })}<input {id} type="file" accept="application/pdf,image/png,image/jpeg" onchange={(e) => (file = e.currentTarget.files?.[0] ?? null)} />{/snippet}</FormField>
		</div>
		<footer><Button variant="outline" onclick={() => (open = false)} disabled={busy}>Cancel</Button><Button type="submit" loading={busy}>Upload</Button></footer>
	</form>
</Dialog>
