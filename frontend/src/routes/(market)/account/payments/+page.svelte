<script lang="ts">
	import Lock from 'phosphor-svelte/lib/Lock';
	import Button from '$lib/ui/Button.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import Switch from '$lib/ui/Switch.svelte';
	import Field from '$lib/ui/rfq/FormField.svelte';
	import BankForm, { type BankInput } from '$lib/ui/orders/BankForm.svelte';
	import BankCard from '$lib/ui/orders/BankCard.svelte';
	import ConfirmDialog from '$lib/ui/orders/ConfirmDialog.svelte';
	import ReauthDialog from '$lib/ui/orders/ReauthDialog.svelte';
	import { Act } from '$lib/orders/act.svelte';
	import { reauth } from '$lib/orders/reauth.svelte';

	let { data } = $props();
	const s = $derived(data.settings);
	const act = new Act();
	let methods = $state<string[]>([...data.settings.methods]);
	let usual = $state(data.settings.usual_terms ?? '');
	let mode = $state<'per_deal' | 'template'>(data.settings.storage_mode);
	let ask = $state(data.settings.require_reauth);
	let changing = $state(!data.settings.details);
	let form = $state<BankInput>({ holder: '', bank: '', account: '', swift: '', currency: 'USD', country: '' });
	let confirm = $state(false);
	const holder = $derived(data.me?.company?.legal_name);
	const preview = $derived(mode === 'template' && s.details ? s.details : null);

	async function save() {
		const body: Record<string, unknown> = { methods, usual_terms: usual.trim() || null, storage_mode: mode, require_reauth: ask };
		if (mode === 'template' && changing) body.details = { ...form, account: form.account.trim() };
		const ok = await act.run('PUT', 'payment-settings', body, 'Payment settings saved');
		if (ok) [confirm, changing] = [false, false];
		else if (act.code === 'REAUTH_REQUIRED') reauth.ask(save);
	}
	function submit(e: SubmitEvent) {
		e.preventDefault();
		act.reset();
		if (mode === 'template' && changing && form.holder.trim() === '' ) return void (act.error = 'Fill in the account details or choose to type them in each deal.');
		if (mode === 'template' && changing) confirm = true;
		else void save();
	}
</script>

<form class="col" style="gap:16px" onsubmit={submit} novalidate autocomplete="off">
	<section class="card ac-card">
		<h2>How a deal is paid</h2>
		<ol class="od-pay" aria-label="How a deal is paid"><li>Details shared</li><li>Buyer pays their bank</li><li>Buyer sends proof</li><li>You confirm</li></ol>
		<p class="od-note">Saudaro records each step. It never holds or moves money.</p>
	</section>
	{#if act.error}<Alert variant="error">{act.error}{#if act.requestId}<br /><small class="od-mono">{act.requestId}</small>{/if}</Alert>{/if}

	<section class="card ac-card"><h2>1. How do you accept payment?</h2>
		<fieldset class="od-choice" style="border:0">
			<label><input type="checkbox" bind:group={methods} value="bank_transfer" /><span>Bank transfer (T/T)</span></label>
			<label><input type="checkbox" bind:group={methods} value="lc" /><span>Letter of credit (L/C)</span></label>
		</fieldset>
		<Field label="Usual terms" optional hint="Shown to buyers only. For example 30% advance, 70% against documents." error={act.fields.usual_terms} count={[usual.length, 80]}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={usual} maxlength="80" /></div>{/snippet}</Field>
	</section>

	<section class="card ac-card"><h2>2. Where do your payment details live?</h2>
		<fieldset class="od-choice"><legend class="sr">Where payment details live</legend>
			<label><input type="radio" bind:group={mode} value="per_deal" /><span>Fill a form for each deal<small>Nothing is saved on your profile.</small></span></label>
			<label><input type="radio" bind:group={mode} value="template" /><span>Save a template<small>Reuse it on new deals. Changes apply to new orders only.</small></span></label>
		</fieldset>
		{#if mode === 'template'}
			{#if s.details && !changing}
				<BankCard details={s.details} orderId="" canCopy={false} />
				<div><Button variant="outline" onclick={() => (changing = true)}>Change details</Button></div>
			{:else}
				<BankForm bind:form errors={act.fields} verified={holder} />
			{/if}
		{/if}
	</section>

	<section class="card ac-card"><h2>3. Safety settings</h2>
		<div class="ac-sw"><Lock size={20} aria-hidden="true" weight="duotone" /><div class="grow"><b>Show details only after the deal is accepted</b><small>Always on. It cannot be turned off.</small></div><Switch checked disabled label="Always on" /></div>
		<div class="ac-sw"><div class="grow"><b>Warn the buyer for 48 hours when details change</b><small>The buyer confirms the change by phone before they see the new details.</small></div><Switch checked disabled label="Always on" /></div>
		<div class="ac-sw"><div class="grow"><b>Ask me to confirm my password</b><small>Before payment details are shown or changed.</small></div><Switch bind:checked={ask} label="Ask me to confirm my password" /></div>
	</section>

	{#if preview}
		<section class="card ac-card"><h2>What the buyer sees</h2><BankCard details={preview} orderId="" canCopy={false} /></section>
	{/if}
	<div class="od-actions"><Button type="submit" loading={act.busy}>Save payment settings</Button></div>
</form>

<ConfirmDialog bind:open={confirm} title="Save these payment details?" text="Changes apply to new orders only. Open orders keep their details." confirm="Save" busy={act.busy} error={act.error} requestId={act.requestId} onconfirm={() => void save()} />
<ReauthDialog />
