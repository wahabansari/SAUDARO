<script lang="ts">
	import { deserialize, enhance } from '$app/forms';
	import { page } from '$app/state';
	import { pushState } from '$app/navigation';
	import AuthLayout from '$lib/ui/AuthLayout.svelte';
	import Field from '$lib/ui/Field.svelte';
	import PasswordField from '$lib/ui/PasswordField.svelte';
	import Select from '$lib/ui/Select.svelte';
	import Button from '$lib/ui/Button.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import EnvelopeSimple from 'phosphor-svelte/lib/EnvelopeSimple';
	import User from 'phosphor-svelte/lib/User';
	import Buildings from 'phosphor-svelte/lib/Buildings';
	import Check from 'phosphor-svelte/lib/Check';
	import ArrowLeft from 'phosphor-svelte/lib/ArrowLeft';
	import ShieldCheck from 'phosphor-svelte/lib/ShieldCheck';
	import { needsConfirmation, suggestPassword } from '$lib/schemas/password';
	import { COUNTRIES } from '$lib/countries';
	import { fieldErrors, signupStep1, signupStep2 } from '$lib/schemas/auth';

	let { form } = $props();

	// Typed values stay in memory only. Reloading the page clears them, passwords included.
	let role = $state<string>('');
	let fullName = $state('');
	let email = $state('');
	let password = $state('');
	let company = $state('');
	let country = $state('');
	let city = $state('');
	let terms = $state(false);

	let busy = $state(false);
	let errors = $state<Record<string, string>>({});
	// A weak or leaked password is allowed when the person ticks the box. Any change to the password asks again.
	let notice = $state<'weak' | 'breached' | null>(null);
	let weakOk = $state(false);
	let showPassword = $state(false);
	let checking = $state(false);
	let lastPassword = '';
	$effect(() => {
		if (password === lastPassword) return;
		lastPassword = password;
		notice = null;
		weakOk = false;
	});
	let cooldown = $state(30);
	let timer: ReturnType<typeof setInterval> | undefined;

	const step = $derived(form?.done ? 3 : (page.state.step ?? 1));
	const steps = ['Account', 'Business', 'Check your email'];
	const err = (name: string) => errors[name] ?? form?.fieldErrors?.[name] ?? null;
	const roles = [
		{ value: 'importer', title: 'Import', text: 'I buy from suppliers abroad' },
		{ value: 'exporter', title: 'Export', text: 'I sell to buyers abroad' },
		{ value: 'both', title: 'Both', text: 'I buy and sell' }
	];

	$effect(() => {
		if (step === 3) {
			clearInterval(timer);
			cooldown = 30;
			timer = setInterval(() => {
				cooldown = Math.max(0, cooldown - 1);
				if (cooldown === 0) clearInterval(timer);
			}, 1000);
		}
		return () => clearInterval(timer);
	});

	function first(): boolean {
		const r = signupStep1.safeParse({ role, fullName, jobTitle: '', email, phone: '', password });
		errors = r.success ? {} : fieldErrors(r.error);
		return r.success;
	}
	function second(): boolean {
		const r = signupStep2.safeParse({ company, country, city, registration: '', website: '', terms });
		errors = r.success ? {} : fieldErrors(r.error);
		return r.success;
	}
	/** Asks the server whether the password has leaked. If that fails the answer is "no", and the final step checks again. */
	async function isBreached(): Promise<boolean> {
		try {
			const body = new FormData();
			body.set('password', password);
			const res = await fetch('?/check', { method: 'POST', body, headers: { 'x-sveltekit-action': 'true' } });
			const out = deserialize(await res.text());
			return out.type === 'success' && out.data?.breached === true;
		} catch {
			return false;
		}
	}
	function suggest() {
		password = suggestPassword();
		showPassword = true;
		errors = Object.fromEntries(Object.entries(errors).filter(([key]) => key !== 'password'));
	}
	function showNotice() {
		queueMicrotask(() => document.getElementById('pw-notice')?.scrollIntoView({ block: 'center', behavior: 'smooth' }));
	}
	async function next() {
		if (!first()) return focusFirstError();
		if (notice && !weakOk) return showNotice(); // the warning is up and the box is not ticked yet
		if (!weakOk) {
			checking = true;
			const breached = await isBreached();
			checking = false;
			notice = breached ? 'breached' : needsConfirmation(password) ? 'weak' : null;
			if (notice) return showNotice();
		}
		pushState('', { step: 2 });
		queueMicrotask(() => document.getElementById('step-title')?.focus());
	}
	function focusFirstError() {
		queueMicrotask(() => {
			const bad = document.querySelector<HTMLElement>('[aria-invalid="true"], .role-error');
			bad?.scrollIntoView({ block: 'center' });
			bad?.focus();
		});
	}
</script>

<svelte:head><title>Create your account · Saudaro</title></svelte:head>

<AuthLayout wide>
	{#if step === 2}
		<button type="button" class="back" onclick={() => history.back()}><ArrowLeft size={16} weight="bold" aria-hidden="true" />Back</button>
	{/if}
	<div class="bar" role="progressbar" aria-label="Sign up progress" aria-valuemin="0" aria-valuemax={steps.length} aria-valuenow={step - 1}>
		<span style="width:{(((step - 1) + 0.5) / steps.length) * 100}%"></span>
	</div>
	<ol class="steps" aria-label="Sign up steps">
		{#each steps as s, i (s)}
			<li class:done={step > i + 1} class:now={step === i + 1} aria-current={step === i + 1 ? 'step' : undefined}>
				<span class="dot">{#if step > i + 1}<Check size={12} weight="bold" />{:else}{i + 1}{/if}</span>
				<span class="name">{s}</span>
			</li>
		{/each}
	</ol>

	{#if step === 3}
		<h1 id="step-title" tabindex="-1">Check your email</h1>
		<p class="sub">We sent a link to <strong>{form?.email ?? email}</strong>. Open it to confirm your address and finish signing up.</p>
		{#if form?.resent}<Alert variant="success">A new link is on its way.</Alert>{/if}
		{#if form?.message && !form?.resent}<Alert variant="error">{form.message}</Alert>{/if}
		<form
			method="POST"
			action="?/resend"
			use:enhance={() => {
				busy = true;
				return async ({ update }) => {
					await update({ reset: false });
					busy = false;
					cooldown = 30;
					clearInterval(timer);
					timer = setInterval(() => {
						cooldown = Math.max(0, cooldown - 1);
						if (cooldown === 0) clearInterval(timer);
					}, 1000);
				};
			}}
		>
			<input type="hidden" name="email" value={form?.email ?? email} />
			<Button type="submit" variant="outline" size="lg" full loading={busy} disabled={cooldown > 0}>
				{cooldown > 0 ? `Send the link again in ${cooldown}s` : 'Send the link again'}
			</Button>
		</form>
		<p class="alt"><a href="/signup" data-sveltekit-reload>Use a different email</a></p>
	{:else}
		<h1 id="step-title" tabindex="-1">{step === 1 ? 'Create your account' : 'About your business'}</h1>
		<p class="sub">{step === 1 ? 'Join Saudaro to trade with verified partners.' : 'Tell us about the company you trade for.'}</p>
		{#if form?.message && !Object.keys(form.fieldErrors ?? {}).length}
			<Alert variant="error">{form.message}</Alert>
		{/if}

		<form
			method="POST"
			action="?/signup"
			novalidate
			use:enhance={({ cancel }) => {
				if (step === 1) {
					cancel();
					next();
					return;
				}
				if (!second()) {
					cancel();
					return focusFirstError();
				}
				busy = true;
				return async ({ update }) => {
					await update({ reset: false });
					busy = false;
					const bad = form?.fieldErrors ?? {};
					if ('role' in bad || 'password' in bad) history.back();
				};
			}}
		>
			<div class:hidden={step !== 1} class="grid">
				<fieldset class="roles">
					<legend>I want to <span class="req">*</span></legend>
					<div class="cards">
						{#each roles as r (r.value)}
							<label class="role" class:picked={role === r.value}>
								<input type="radio" name="role" value={r.value} bind:group={role} />
								<span class="radio" aria-hidden="true"></span>
								<span><strong>{r.title}</strong><small>{r.text}</small></span>
							</label>
						{/each}
					</div>
					{#if err('role')}<p class="role-error" tabindex="-1">{err('role')}</p>{/if}
				</fieldset>
				<Field label="Full name" name="fullName" placeholder="Your name as on your ID" bind:value={fullName} error={err('fullName')} autocomplete="name" required enterkeyhint="next">
					{#snippet icon()}<User size={20} weight="duotone" />{/snippet}
				</Field>
				<Field label="Work email" name="email" type="email" bind:value={email} error={err('email')} autocomplete="email" inputmode="email" placeholder="you@company.com" required enterkeyhint="next">
					{#snippet icon()}<EnvelopeSimple size={20} weight="duotone" />{/snippet}
				</Field>
				<div>
					<PasswordField label="Password" name="password" placeholder="At least 12 characters" bind:value={password} bind:shown={showPassword} error={err('password')} autocomplete="new-password" meter />
					<button type="button" class="suggest" onclick={suggest}><ShieldCheck size={16} weight="duotone" aria-hidden="true" />Suggest a strong password</button>
				</div>
				{#if notice}
					<div id="pw-notice" class="notice" tabindex="-1">
						<Alert variant="warning">
							<strong>{notice === 'breached' ? 'This password has appeared in a data breach.' : 'This password is easy to guess.'}</strong>
							<span class="why">{notice === 'breached' ? 'Attackers may already have it. ' : ''}A strong password protects your company and your deals.</span>
							<button type="button" class="suggest inline" onclick={suggest}>Use a strong password instead</button>
						</Alert>
						<label class="terms">
							<input type="checkbox" name="weakOk" bind:checked={weakOk} />
							<span class="tick" aria-hidden="true"></span>
							<span>{notice === 'breached' ? 'This password has leaked before, I still want to continue with it.' : 'My password is weak, I want to continue with it.'}</span>
						</label>
					</div>
				{/if}
			</div>

			<div class:hidden={step !== 2} class="grid">
				<Field label="Company legal name" name="company" placeholder="Registered company name" bind:value={company} error={err('company')} autocomplete="organization" required enterkeyhint="next">
					{#snippet icon()}<Buildings size={20} weight="duotone" />{/snippet}
				</Field>
				<div class="pair">
					<div class="select">
						<label for="country">Country <span class="req">*</span></label>
						<Select id="country" name="country" fill label="Country" placeholder="Choose a country" bind:value={country} options={COUNTRIES.map((c) => [c.code, c.name])} invalid={!!err('country')} />
						<p class="slot err">{err('country') ?? ''}</p>
					</div>
					<Field label="City" name="city" placeholder="e.g. Karachi" bind:value={city} error={err('city')} autocomplete="address-level2" enterkeyhint="next" />
				</div>
				<div>
					<label class="terms">
						<input type="checkbox" name="terms" bind:checked={terms} aria-invalid={err('terms') ? 'true' : undefined} />
						<span class="tick" aria-hidden="true"></span>
						<span>I agree to the <a href="/terms" target="_blank" rel="noopener">Terms</a> and <a href="/privacy" target="_blank" rel="noopener">Privacy Policy</a>.</span>
					</label>
					{#if err('terms')}<p class="slot err">{err('terms')}</p>{/if}
				</div>
			</div>

			<div class="actions">
				{#if step === 2}
					<Button type="submit" size="lg" loading={busy} full>Create account</Button>
				{:else}
					<Button type="submit" size="lg" full loading={checking}>Continue</Button>
				{/if}
			</div>
		</form>
		<p class="alt">Already have an account? <a href="/login">Sign in</a></p>
	{/if}
</AuthLayout>

<style>
	h1 {
		font-size: 30px;
		line-height: 1.2;
		outline: 0;
	}
	.sub {
		color: var(--muted);
		margin: 6px 0 20px;
	}
	.suggest {
		display: inline-flex;
		align-items: center;
		gap: 6px;
		margin-top: -2px;
		padding: 4px 0;
		border: 0;
		background: none;
		color: var(--brand);
		font: 500 13px var(--f);
		cursor: pointer;
	}
	.suggest:hover {
		text-decoration: underline;
	}
	.suggest.inline {
		display: block;
		margin-top: 6px;
		padding: 0;
		color: inherit;
		text-decoration: underline;
	}
	.notice {
		display: flex;
		flex-direction: column;
		gap: 12px;
		outline: 0;
	}
	.why {
		display: block;
		margin-top: 2px;
	}
	.back {
		display: inline-flex;
		align-items: center;
		gap: 6px;
		margin: 0 0 14px;
		padding: 4px 8px 4px 0;
		border: 0;
		background: none;
		color: var(--ink2);
		font: 500 14px var(--f);
		cursor: pointer;
	}
	.back:hover {
		color: var(--brand);
	}
	.back:focus-visible {
		outline: none;
		box-shadow: var(--focus-shadow);
		border-radius: 6px;
	}
	.steps {
		display: flex;
		gap: 8px;
		list-style: none;
		padding: 0;
		margin: 0 0 24px;
	}
	.steps li {
		display: flex;
		align-items: center;
		gap: 8px;
		flex: 1;
		font-size: 12.5px;
		color: var(--muted);
	}
	.steps li.now {
		color: var(--ink);
		font-weight: 600;
	}
	.dot {
		display: grid;
		place-items: center;
		width: 22px;
		height: 22px;
		border-radius: 50%;
		background: var(--s2);
		font-size: 11.5px;
		font-weight: 600;
		flex: none;
	}
	.now .dot {
		background: var(--brand);
		color: #fff;
	}
	/* A finished step turns green, so blue always means "you are here". */
	.done {
		color: var(--ok);
	}
	.done .dot {
		background: var(--ok);
		color: #fff;
	}
	.bar {
		height: 4px;
		margin: 0 0 14px;
		border-radius: 99px;
		background: var(--s2);
		overflow: hidden;
	}
	.bar span {
		display: block;
		height: 100%;
		border-radius: inherit;
		background: var(--ok);
		transition: width 0.4s var(--ease-out);
	}
	@media (prefers-reduced-motion: reduce) {
		.bar span {
			transition: none;
		}
	}
	@media (max-width: 559px) {
		.steps .name {
			display: none;
		}
		.steps li.now .name {
			display: inline;
		}
	}
	.grid {
		display: flex;
		flex-direction: column;
		gap: 4px;
	}
	.hidden {
		display: none;
	}
	.pair {
		display: grid;
		grid-template-columns: 1fr;
		gap: 4px;
	}
	@media (min-width: 560px) {
		.pair {
			grid-template-columns: 1fr 1fr;
			gap: 14px;
		}
	}
	fieldset {
		border: 0;
		padding: 0;
		margin: 0 0 10px;
	}
	legend {
		font-size: 13px;
		font-weight: 600;
		margin-bottom: 8px;
		padding: 0;
	}
	.req {
		color: var(--bad);
	}
	.cards {
		display: grid;
		grid-template-columns: 1fr;
		gap: 10px;
	}
	@media (min-width: 560px) {
		.cards {
			grid-template-columns: repeat(3, 1fr);
		}
	}
	.role {
		position: relative;
		display: flex;
		gap: 10px;
		align-items: flex-start;
		padding: 12px;
		border: 1px solid var(--line2);
		background: transparent;
		border-radius: var(--r-lg);
		cursor: pointer;
		transition:
			border-color var(--t-fast) var(--ease-std),
			background-color var(--t-fast) var(--ease-std);
	}
	.role:hover {
		border-color: #b9c7de;
	}
	.role.picked {
		border-color: var(--brand);
		box-shadow: var(--focus-shadow);
	}
	.role input {
		position: absolute;
		opacity: 0;
	}
	.role:has(input:focus-visible) {
		outline: 2px solid var(--brand);
		outline-offset: 2px;
	}
	.radio {
		flex: none;
		width: 18px;
		height: 18px;
		margin-top: 2px;
		border-radius: 50%;
		border: 1.5px solid var(--line2);
		background: var(--s0);
	}
	.picked .radio {
		border: 5px solid var(--brand);
	}
	.role strong,
	.role small {
		display: block;
	}
	.role small {
		color: var(--muted);
		font-size: 12px;
	}
	.role-error,
	.err {
		color: var(--bad);
		font-size: 12px;
		margin-top: 6px;
	}
	.select {
		display: flex;
		flex-direction: column;
		gap: 6px;
	}
	.select label {
		font-size: 13px;
		font-weight: 600;
	}
	select {
		min-height: 44px;
		padding: 0 12px;
		border: 1px solid var(--line2);
		border-radius: var(--r-lg);
		background: var(--s0);
		font: inherit;
		font-size: 16px;
		color: var(--ink);
	}
	select:focus {
		outline: 0;
		border-color: var(--brand);
		box-shadow: var(--focus-shadow);
	}
	select[aria-invalid='true'] {
		border-color: var(--bad);
	}
	.slot {
		min-height: 18px;
		margin: 0;
	}
	@media (min-width: 561px) {
		select {
			min-height: 40px;
			font-size: 14px;
		}
	}
	.terms {
		display: flex;
		align-items: flex-start;
		gap: 10px;
		font-size: 13px;
		cursor: pointer;
		margin-top: 4px;
	}
	.terms input {
		position: absolute;
		opacity: 0;
	}
	.tick {
		flex: none;
		width: 18px;
		height: 18px;
		margin-top: 1px;
		border-radius: 5px;
		border: 1.5px solid var(--line2);
		display: grid;
		place-items: center;
		transition: background-color 120ms var(--ease-std);
	}
	.terms input:checked + .tick {
		background: var(--brand);
		border-color: var(--brand);
	}
	.terms input:checked + .tick::after {
		content: '';
		width: 9px;
		height: 5px;
		border: 2px solid #fff;
		border-top: 0;
		border-right: 0;
		transform: rotate(-45deg) translate(1px, -1px);
	}
	.terms input:focus-visible + .tick {
		outline: 2px solid var(--brand);
		outline-offset: 2px;
	}
	.actions {
		display: flex;
		gap: 10px;
		margin-top: 18px;
	}
	@media (max-width: 559px) {
		.actions {
			flex-direction: column-reverse;
		}
	}
	.alt {
		margin-top: 22px;
		text-align: center;
		color: var(--muted);
		font-size: 13px;
	}
	:global(.alert) {
		margin-bottom: 14px;
	}
</style>
