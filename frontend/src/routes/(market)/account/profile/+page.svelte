<script lang="ts">
	import { invalidateAll } from '$app/navigation';
	import FormField from '$lib/ui/rfq/FormField.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import Button from '$lib/ui/Button.svelte';
	import { ApiFail, call, describe, upload, type FieldErrors } from '$lib/rfq/client';
	import { CURRENCIES } from '$lib/rfq/format';
	import { toasts } from '$lib/market/state.svelte';

	let { data } = $props();
	const p = $derived(data.me.profile);
	let name = $state('');
	let title = $state('');
	let phone = $state('');
	let cur = $state('USD');
	let busy = $state(false);
	let errors = $state<FieldErrors>({});
	let banner = $state<string | null>(null);
	let preview = $state<string | null>(null);
	let avatarBusy = $state(false);
	let progress = $state(0);
	let cancel: AbortController | null = null;
	$effect(() => {
		name = p.full_name;
		title = p.job_title ?? '';
		phone = p.phone ?? '';
		cur = p.display_currency;
	});
	const dirty = $derived(name !== p.full_name || title !== (p.job_title ?? '') || phone !== (p.phone ?? '') || cur !== p.display_currency);

	async function save() {
		if (busy) return;
		errors = {};
		banner = null;
		if (name.trim().length < 2) return void (errors = { full_name: 'Enter your full name.' });
		busy = true;
		try {
			await call('PATCH', 'me', {
				full_name: name.trim(), display_currency: cur,
				...(title.trim() ? { job_title: title.trim() } : {}), ...(phone.trim() ? { phone: phone.trim() } : {})
			});
			document.cookie = `sd_cur=${cur}; path=/; max-age=31536000; samesite=lax`;
			toasts.push('Profile saved');
			await invalidateAll();
		} catch (e) {
			if (e instanceof ApiFail) errors = e.fields;
			banner = describe(e);
		} finally {
			busy = false;
		}
	}
	async function pick(e: Event & { currentTarget: HTMLInputElement }) {
		const f = e.currentTarget.files?.[0];
		e.currentTarget.value = '';
		if (!f) return;
		if (!['image/png', 'image/jpeg', 'image/webp'].includes(f.type) || f.size > 2_000_000) return void toasts.push('Choose a PNG, JPG or WebP image up to 2 MB.');
		preview = URL.createObjectURL(f);
		avatarBusy = true;
		progress = 0;
		cancel = new AbortController();
		try {
			await upload('me/avatar', f, {}, { onProgress: (n) => (progress = n), signal: cancel.signal });
			toasts.push('Photo updated');
			await invalidateAll();
		} catch (err) {
			if (!(err instanceof ApiFail && err.code === 'ABORTED')) toasts.push(describe(err));
		} finally {
			cancel = null;
			avatarBusy = false;
			preview = null;
		}
	}
</script>

<section class="card ac-card">
	<h2>Personal details</h2>
	<div class="row g12" style="align-items:center">
		<span class="ac-av" class:busy={avatarBusy}>{#if preview ?? p.avatar_url}<img src={preview ?? p.avatar_url} alt="Your photo" />{:else}{p.full_name.slice(0, 1).toUpperCase()}{/if}</span>
		{#if avatarBusy}
			<div class="up" role="progressbar" aria-label="Uploading photo" aria-valuemin="0" aria-valuemax="100" aria-valuenow={progress}>
				<div class="up-top"><b>{progress < 100 ? 'Uploading' : 'Processing'}</b><span>{progress}%</span><button type="button" class="np-link" onclick={() => cancel?.abort()}>Cancel</button></div>
				<div class="up-bar"><span style="width:{progress}%" class:done={progress >= 100}></span></div>
			</div>
		{:else}
			<label class="btn btn-o">Change photo<input type="file" hidden accept="image/png,image/jpeg,image/webp" onchange={pick} /></label>
		{/if}
	</div>
	<form class="col" style="gap:16px" onsubmit={(e) => { e.preventDefault(); void save(); }} novalidate>
		{#if banner}<Alert variant="error">{banner}</Alert>{/if}
		<FormField label="Full name" error={errors.full_name}>{#snippet children({ id, describedby, invalid })}<div class="inp" class:bad={invalid}><input {id} bind:value={name} maxlength="100" autocomplete="name" aria-describedby={describedby} aria-invalid={invalid} /></div>{/snippet}</FormField>
		<FormField label="Work email" hint="To change your email, contact support.">{#snippet children({ id })}<div class="inp"><input {id} value={p.email ?? ''} readonly /></div>{/snippet}</FormField>
		<div class="rq-two">
			<FormField label="Job title" optional error={errors.job_title}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={title} maxlength="120" autocomplete="organization-title" /></div>{/snippet}</FormField>
			<FormField label="Mobile" optional error={errors.phone}>{#snippet children({ id })}<div class="inp"><input {id} type="tel" bind:value={phone} maxlength="24" autocomplete="tel" /></div>{/snippet}</FormField>
		</div>
		<FormField label="Display currency" hint="Prices across the site are shown in this currency.">
			{#snippet children({ id })}<div class="inp sel"><select {id} bind:value={cur}>{#each CURRENCIES as c (c)}<option>{c}</option>{/each}</select></div>{/snippet}
		</FormField>
		<div class="row g8" style="justify-content:flex-end"><Button type="submit" loading={busy} disabled={!dirty}>Save changes</Button></div>
	</form>
</section>
