<script lang="ts">
	import { invalidateAll } from '$app/navigation';
	import FormField from '$lib/ui/rfq/FormField.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import Button from '$lib/ui/Button.svelte';
	import { ApiFail, call, describe, upload, type FieldErrors } from '$lib/rfq/client';
	import { COUNTRY_LIST } from '$lib/rfq/format';
	import { toasts } from '$lib/market/state.svelte';

	let { data } = $props();
	const s = $derived(data.store);
	const canEdit = $derived(['owner', 'admin'].includes(data.role ?? ''));
	const BANDS = ['1-10', '11-50', '51-200', '201-500', '501-1000', '1000+'];
	let name = $state('');
	let country = $state('AE');
	let city = $state('');
	let about = $state('');
	let main = $state('');
	let kind = $state('manufacturer');
	let year = $state('');
	let band = $state('');
	let markets = $state<string[]>([]);
	let busy = $state(false);
	let errors = $state<FieldErrors>({});
	let banner = $state<string | null>(null);
	let missing = $state<string[]>([]);
	$effect(() => {
		if (!s) return;
		name = s.display_name ?? '';
		country = s.country ?? 'AE';
		city = s.city ?? '';
		about = s.about ?? '';
		main = s.main_products ?? '';
		year = s.year_established ? String(s.year_established) : '';
		band = s.employees_band ?? '';
		markets = s.export_markets ?? [];
	});

	async function save() {
		if (busy) return;
		errors = {};
		banner = null;
		if (name.trim().length < 2) return void (errors = { display_name: 'Enter the store name.' });
		if (!city.trim()) return void (errors = { city: 'Enter the city.' });
		busy = true;
		try {
			const body = {
				display_name: name.trim(), country, city: city.trim(), about: about.trim(), main_products: main.trim(), business_type: kind
			};
			if (s?.exists) {
				await call('PATCH', 'store', {
					...body, export_markets: markets, ...(year ? { year_established: Number(year) } : {}), ...(band ? { employees_band: band } : {})
				});
			} else {
				await call('POST', 'store', body);
			}
			toasts.push('Store saved');
			await invalidateAll();
		} catch (e) {
			if (e instanceof ApiFail) errors = e.fields;
			banner = describe(e);
		} finally {
			busy = false;
		}
	}
	async function toggle(publish: boolean) {
		busy = true;
		missing = [];
		try {
			await call('POST', publish ? 'store/publish' : 'store/unpublish');
			toasts.push(publish ? 'Your store is live' : 'Your store is hidden');
			await invalidateAll();
		} catch (e) {
			if (e instanceof ApiFail && Array.isArray(e.extra.missing)) missing = e.extra.missing as string[];
			banner = describe(e);
		} finally {
			busy = false;
		}
	}
	async function pick(which: 'logo' | 'cover', e: Event & { currentTarget: HTMLInputElement }) {
		const f = e.currentTarget.files?.[0];
		e.currentTarget.value = '';
		if (!f) return;
		try {
			await upload(`store/${which}`, f);
			toasts.push(which === 'logo' ? 'Logo updated' : 'Cover updated');
			await invalidateAll();
		} catch (err) {
			toasts.push(describe(err));
		}
	}
	const toggleMarket = (c: string) => (markets = markets.includes(c) ? markets.filter((x) => x !== c) : [...markets, c]);
</script>

<div class="col" style="gap:20px;max-width:760px">
	{#if s?.exists}
		<section class="card ac-card">
			<div class="row g8" style="justify-content:space-between"><h2>Visibility</h2><span class="chip {s.status === 'published' ? 'ok' : ''}">{s.status}</span></div>
			{#if banner && !errors.display_name}<Alert variant="error">{banner}</Alert>{/if}
			{#if s.status === 'published'}
				<p class="muted sm">Your store is visible to buyers.</p>
				{#if canEdit}<div><Button variant="outline" onclick={() => toggle(false)} loading={busy}>Hide store</Button></div>{/if}
			{:else}
				{#if s.missing_to_publish.length || missing.length}<Alert variant="warning">Before you can publish, add: {(missing.length ? missing : s.missing_to_publish).join(', ')}.</Alert>{:else}<p class="muted sm">Ready to publish.</p>{/if}
				{#if canEdit}<div><Button onclick={() => toggle(true)} loading={busy} disabled={s.missing_to_publish.length > 0}>Publish store</Button></div>{/if}
			{/if}
		</section>
		<section class="card ac-card">
			<h2>Logo and cover</h2>
			<div class="row g12" style="align-items:center;flex-wrap:wrap">
				<span class="ac-av">{#if s.logo}<img src={s.logo} alt="Store logo" />{:else}{(s.display_name ?? '?').slice(0, 1)}{/if}</span>
				{#if canEdit}<label class="btn btn-o">Upload logo<input type="file" hidden accept="image/png,image/jpeg,image/webp" onchange={(e) => pick('logo', e)} /></label>
				<label class="btn btn-o">Upload cover<input type="file" hidden accept="image/png,image/jpeg,image/webp" onchange={(e) => pick('cover', e)} /></label>{/if}
			</div>
			{#if s.cover}<img src={s.cover} alt="Store cover" style="width:100%;max-height:180px;object-fit:cover;border-radius:10px" />{/if}
		</section>
	{/if}
	<section class="card ac-card">
		<h2>{s?.exists ? 'Store details' : 'Create your store'}</h2>
		<form class="col" style="gap:16px" onsubmit={(e) => { e.preventDefault(); void save(); }} novalidate>
			{#if banner && errors.display_name}<Alert variant="error">{banner}</Alert>{/if}
			<FormField label="Store name" error={errors.display_name}>{#snippet children({ id, invalid })}<div class="inp" class:bad={invalid}><input {id} bind:value={name} maxlength="80" readonly={!canEdit} /></div>{/snippet}</FormField>
			<div class="rq-two">
				<FormField label="Country" error={errors.country}>{#snippet children({ id })}<div class="inp sel"><select {id} bind:value={country} disabled={!canEdit}>{#each COUNTRY_LIST as k (k.code)}<option value={k.code}>{k.name}</option>{/each}</select></div>{/snippet}</FormField>
				<FormField label="City" error={errors.city}>{#snippet children({ id, invalid })}<div class="inp" class:bad={invalid}><input {id} bind:value={city} maxlength="100" readonly={!canEdit} /></div>{/snippet}</FormField>
				<FormField label="Business type">{#snippet children({ id })}<div class="inp sel"><select {id} bind:value={kind} disabled={!canEdit}><option value="manufacturer">Manufacturer</option><option value="trading">Trading company</option><option value="other">Other</option></select></div>{/snippet}</FormField>
				{#if s?.exists}<FormField label="Year established" optional error={errors.year_established}>{#snippet children({ id })}<div class="inp"><input {id} inputmode="numeric" bind:value={year} maxlength="4" readonly={!canEdit} /></div>{/snippet}</FormField>{/if}
			</div>
			<FormField label="Main products" optional hint="A short line, for example “Basmati rice, sella rice”." error={errors.main_products}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={main} maxlength="300" readonly={!canEdit} /></div>{/snippet}</FormField>
			<FormField label="About your company" optional error={errors.about}>{#snippet children({ id })}<div class="inp ta"><textarea {id} rows="5" bind:value={about} maxlength="3000" readonly={!canEdit}></textarea></div>{/snippet}</FormField>
			{#if s?.exists}
				<FormField label="Team size" optional>{#snippet children({ id })}<div class="inp sel"><select {id} bind:value={band} disabled={!canEdit}><option value="">Not set</option>{#each BANDS as b (b)}<option>{b}</option>{/each}</select></div>{/snippet}</FormField>
				<fieldset class="fld"><legend>Markets you export to</legend>
					<div class="chips">{#each COUNTRY_LIST.slice(0, 60) as k (k.code)}<button type="button" class="chip" class:on={markets.includes(k.code)} aria-pressed={markets.includes(k.code)} disabled={!canEdit} onclick={() => toggleMarket(k.code)}>{k.name}</button>{/each}</div>
				</fieldset>
			{/if}
			{#if canEdit}<div class="row g8" style="justify-content:flex-end"><Button type="submit" loading={busy}>{s?.exists ? 'Save store' : 'Create store'}</Button></div>{/if}
		</form>
	</section>
</div>
