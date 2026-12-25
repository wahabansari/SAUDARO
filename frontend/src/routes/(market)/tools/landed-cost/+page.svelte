<script lang="ts">
	import InfoTip from '$lib/ui/InfoTip.svelte';
	import Select from '$lib/ui/Select.svelte';
	import { untrack, onDestroy } from 'svelte';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import Alert from '$lib/ui/Alert.svelte';
	import Button from '$lib/ui/Button.svelte';
	import Faq from '$lib/ui/m6/Faq.svelte';
	import Crumbs from '$lib/ui/m6/Crumbs.svelte';
	import CostBreakdown from '$lib/ui/m6/CostBreakdown.svelte';
	import EstimatesPanel from '$lib/ui/m6/EstimatesPanel.svelte';
	import HsPicker from '$lib/ui/m6/HsPicker.svelte';
	import MoneyField from '$lib/ui/m6/MoneyField.svelte';
	import PortCombobox from '$lib/ui/m6/PortCombobox.svelte';
	import Dialog from '$lib/ui/rfq/Dialog.svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	import { currency, gate, toasts } from '$lib/market/state.svelte';
	import { LandedCost } from '$lib/m6/landed.svelte';
	import { calcErrorText, filledCount, stateFromInputs } from '$lib/m6/landed';
	import { OFFLINE, readFail, waitText, type ApiFail } from '$lib/m6/api';
	import { dayText, parseHs, showHs } from '$lib/m6/text';
	import { estimateNameSchema } from '$lib/schemas/m6';
	import type { EstimateDetail, EstimateRow, Port } from '$lib/m6/types';

	let { data } = $props();
	const options = data.options;
	const initialShow = options && options.currencies.includes(currency.code) ? currency.code : 'USD';
	const lc = options ? new LandedCost(options, initialShow) : null;
	if (lc && data.hs) lc.s.hsCode = data.hs.code;
	onDestroy(() => lc?.destroy());

	$effect(() => {
		const p = lc?.built.payload ?? null;
		void JSON.stringify(p);
		untrack(() => lc?.schedule(p));
	});

	let pick = $state(false);
	let estimates = $state<EstimateRow[]>(data.estimates);
	let saving = $state(false);
	let saveBusy = $state(false);
	let saveName = $state('');
	let saveErr = $state<string | null>(null);
	let resetAsk = $state(false);
	let rfqBusy = $state(false);
	let hsInfo = $state(data.hs);
	let hsSeq = 0;

	const canSave = $derived(['owner', 'admin', 'sales'].includes(data.role ?? ''));
	const canDelete = $derived(['owner', 'admin'].includes(data.role ?? ''));
	const here = $derived(page.url.pathname + page.url.search);
	const countryName = $derived(options?.countries.find((c) => c.country === lc?.s.destinationPort?.country)?.name ?? lc?.s.destinationPort?.country ?? '');
	const hsDuty = $derived(hsInfo?.duties.find((d) => d.country === lc?.s.destinationPort?.country));
	const busy = $derived(lc?.status === 'loading');
	const dutyHint = $derived(lc?.result?.lines.find((l) => l.key === 'duty')?.rate_pct);
	const taxHint = $derived(lc?.result?.lines.find((l) => l.key === 'tax')?.rate_pct);
	const unit0 = lc?.s.unit;
	const unitChanged = $derived(!!lc && lc.s.unit !== unit0 && !!lc.s.price);
	const termHelp = $derived(lc?.term?.summary ?? '');

	async function loadHs(code: string | null) {
		const mine = ++hsSeq;
		if (!code) { hsInfo = null; return; }
		try {
			const res = await fetch(`/api/v1/public/hs/${code}`);
			if (res.ok && mine === hsSeq) hsInfo = await res.json();
			else if (mine === hsSeq) hsInfo = null;
		} catch { if (mine === hsSeq) hsInfo = null; }
	}
	function hsInput(e: Event & { currentTarget: HTMLInputElement }) {
		const v = e.currentTarget.value.replace(/[^\d.\s]/g, '');
		if (!lc) return;
		lc.s.hsCode = v.replace(/[.\s]/g, '').slice(0, 6);
		lc.edit();
		void loadHs(parseHs(lc.s.hsCode));
	}
	function hsPicked(code: string) { if (!lc) return; lc.s.hsCode = code; lc.edit(); void loadHs(code); }

	async function refreshEstimates() {
		try {
			const res = await fetch('/api/v1/me/landed-cost-estimates?limit=50');
			if (res.ok) estimates = ((await res.json()) as { items: EstimateRow[] }).items;
		} catch { /* the list stays as it was */ }
	}
	function openSave() {
		if (!lc?.built.payload) return;
		if (!data.signedIn) return gate.show('to save an estimate');
		saveName = [lc.s.productName.trim() || 'Estimate', lc.s.destinationPort?.name].filter(Boolean).join(' to ').slice(0, 80);
		saveErr = null;
		saving = true;
	}
	async function save() {
		const name = estimateNameSchema.safeParse(saveName);
		if (!name.success) { saveErr = name.error.issues[0].message; return; }
		saveBusy = true; saveErr = null;
		try {
			const res = await fetch('/api/v1/me/landed-cost-estimates', { method: 'POST', headers: { origin: location.origin, 'content-type': 'application/json' }, body: JSON.stringify({ name: name.data, inputs: lc?.built.payload }) });
			if (!res.ok) throw await readFail(res);
			saving = false;
			toasts.push('Estimate saved');
			await refreshEstimates();
		} catch (e) {
			const f = (e as ApiFail).code ? (e as ApiFail) : OFFLINE;
			if (f.status === 401) { saving = false; gate.show('to save an estimate'); }
			else if (f.code === 'ESTIMATE_LIMIT') saveErr = 'You have 50 saved estimates. Delete one to save a new one.';
			else if (f.code === 'FORBIDDEN' || f.status === 403) saveErr = 'Your role cannot save estimates. Ask an admin.';
			else saveErr = f.status === 429 ? waitText(f) : f.message;
		} finally { saveBusy = false; }
	}
	async function portFor(code: string | undefined): Promise<Port | null> {
		if (!code) return null;
		try {
			const res = await fetch(`/api/v1/public/ports?q=${encodeURIComponent(code)}&limit=5`);
			const body = (await res.json()) as { items: Port[] };
			return body.items.find((p) => p.unlocode === code) ?? { unlocode: code, name: code, country: '', sea: true, air: false };
		} catch { return { unlocode: code, name: code, country: '', sea: true, air: false }; }
	}
	async function openEstimate(id: string) {
		try {
			const res = await fetch(`/api/v1/me/landed-cost-estimates/${id}`);
			if (res.status === 404) { estimates = estimates.filter((e) => e.id !== id); return toasts.push('This estimate no longer exists'); }
			if (!res.ok) throw new Error();
			const d = (await res.json()) as EstimateDetail;
			const [origin, destination] = await Promise.all([portFor(d.inputs.origin_port), portFor(d.inputs.destination_port)]);
			lc?.open(stateFromInputs(d.inputs, { origin, destination }), d.result, dayText(d.created_at), d.fx_day);
			void loadHs(parseHs(d.inputs.hs_code));
			document.getElementById('result')?.scrollIntoView({ behavior: 'smooth' });
		} catch { toasts.push('We could not open that estimate. Please try again.'); }
	}
	async function removeEstimate(id: string) {
		try {
			const res = await fetch(`/api/v1/me/landed-cost-estimates/${id}`, { method: 'DELETE', headers: { origin: location.origin } });
			if (res.ok || res.status === 404) { estimates = estimates.filter((e) => e.id !== id); toasts.push(res.ok ? 'Estimate deleted' : 'This estimate no longer exists'); }
			else toasts.push('We could not delete that. Please try again.');
		} catch { toasts.push('You seem to be offline.'); }
	}
	async function rfq() {
		if (!lc?.built.payload) return;
		const p = lc.built.payload;
		rfqBusy = true;
		try {
			const res = await fetch('/api/v1/public/tools/prefills', { method: 'POST', headers: { origin: location.origin, 'content-type': 'application/json' }, body: JSON.stringify({
				kind: 'rfq', ...(p.product_name ? { product_name: p.product_name } : {}), ...(p.hs_code ? { hs_code: p.hs_code } : {}), quantity: p.quantity, unit: p.unit, incoterm: p.incoterm,
				...(lc.s.destinationPort?.country ? { destination_country: lc.s.destinationPort.country } : {}), ...(p.destination_port ? { destination_port: p.destination_port } : {}), unit_price: p.unit_price }) });
			if (!res.ok) throw await readFail(res);
			const { token } = (await res.json()) as { token: string };
			await goto(`/rfqs/new?prefill=${encodeURIComponent(token)}`);
		} catch { toasts.push('We could not start the RFQ. Please try again.'); } finally { rfqBusy = false; }
	}
	function doReset() { lc?.reset(initialShow); void loadHs(null); resetAsk = false; }
	function reset() { if (lc && filledCount(lc.s) > 3) resetAsk = true; else doReset(); }

	const FAQS = [
		{ q: 'Is this a quote?', a: 'No. It is an estimate made from the numbers you type and the latest duty and exchange rates we have. Confirm freight and customs with your agent.' },
		{ q: 'Where do the duty rates come from?', a: 'From our tariff table. Each rate is shown with the date it was last checked. You can type your own rate to override it.' },
		{ q: 'Why is freight not worked out for me?', a: 'Freight changes every week and with the route. Type the amount from your forwarder or quote.' },
		{ q: 'Is my data saved?', a: 'The numbers stay in this page only. Closing the tab clears them, unless you press Save estimate while signed in.' }
	];
</script>

<Meta title="Landed cost calculator" description="Add freight, insurance, duty and tax to the supplier price and see the real cost of an import, with the date of every rate." noindex={data.hasQuery} />
<div class="wrap m6">
	<div class="ph">
	<Crumbs trail={[['Tools', '/tools/landed-cost']]} current="Landed cost calculator" />
	<h1>Landed cost calculator</h1>
	<p class="lead">See what an import really costs once freight, insurance, duty and tax are added to the supplier price.</p>
	</div>
	<p class="note">Estimates only. Your numbers stay in this page and are not stored unless you save an estimate.</p>

	{#if !lc || !options}
		<div style="margin-top:20px"><Alert variant="error">The calculator is not available now. <a href="/tools/landed-cost">Try again</a> in a minute.</Alert></div>
	{:else}
		{#if data.hsAsked && !data.hs}<div style="margin-top:12px"><Alert variant="warning">We could not find that HS code. You can still type one below.</Alert></div>{/if}
		{#if lc.saved}<div class="m6-banner" style="margin-top:12px"><span>Saved on {lc.saved.on}.{#if lc.saved.fx} Rates from {dayText(lc.saved.fx)}.{/if}</span><Button size="sm" variant="outline" onclick={() => lc.retry()}>Calculate again</Button></div>{/if}

		<div class="m6-tool">
			<form onsubmit={(e) => e.preventDefault()} novalidate>
				<section class="card m6-sec" aria-labelledby="c1"><h2 id="c1">Product and price</h2>
					<div class="m6-f"><div class="m6-lr"><label for="lc-name">Product name <span class="note">(optional)</span></label><InfoTip label="Product name" text="A name for your own reference. It is saved with the estimate." /></div><input id="lc-name" class="m6-in" bind:value={lc.s.productName} oninput={() => lc.edit()} maxlength="120" dir="auto" />{#if lc.errors.productName}<span class="err">{lc.errors.productName}</span>{/if}</div>
					<div class="m6-f"><div class="m6-lr"><label for="lc-hs">HS code <span class="note">(optional)</span></label><InfoTip label="HS code" text="The international product code used by customs. It lets us look up the duty rate. Use Find HS code if unsure." /></div>
						<div class="m6-ig"><input id="lc-hs" class="m6-in" class:bad={lc.errors.hsCode} inputmode="numeric" value={lc.s.hsCode ? showHs(lc.s.hsCode) : ''} oninput={hsInput} maxlength="7" placeholder="1006.30" aria-invalid={!!lc.errors.hsCode} /><Button variant="outline" onclick={() => (pick = true)}>Find HS code</Button></div>
						{#if lc.errors.hsCode}<span class="err">{lc.errors.hsCode}</span>{/if}
						{#if hsInfo}<span class="hint"><b>What this code means:</b> {hsInfo.plain_words ?? hsInfo.parts[2]?.title}{#if hsDuty} · Duty {hsDuty.pct}% in {countryName} (checked {dayText(hsDuty.checked_on)}){/if}</span>{/if}
					</div>
					<div class="m6-row">
						<MoneyField label="Quantity" tip="How much you are buying, in the unit chosen on the right." bind:value={lc.s.quantity} error={lc.errors.quantity} onedit={() => lc.edit()} />
						<div class="m6-f"><div class="m6-lr"><label for="lc-unit">Unit of measure</label><InfoTip label="Unit of measure" text="The unit your quantity and supplier price are quoted in, for example tonne or kilogram." /></div><select id="lc-unit" class="m6-in" bind:value={lc.s.unit} onchange={() => lc.edit()}>{#each options.units as u (u.code)}<option value={u.code}>{u.label}</option>{/each}</select>{#if unitChanged}<span class="hint">Check your price per {lc.s.unit}</span>{/if}</div>
					</div>
					<MoneyField label="Supplier price (per {lc.s.unit})" tip="The price your supplier quotes for one unit, before freight, insurance, duty and tax." bind:value={lc.s.price} currency={lc.s.priceCurrency} currencies={options.currencies} error={lc.errors.price} onedit={() => lc.edit()} oncurrency={(c) => lc.setCurrency(c)} suffix="/ {lc.s.unit}" />
				</section>

				<section class="card m6-sec" aria-labelledby="c2"><h2 id="c2">Shipping</h2>
					<div class="m6-f"><div class="m6-lr"><label for="lc-term">Trade term (Incoterm)</label><InfoTip label="Trade term" text="Decides who pays for freight, insurance and duty. For example FOB: the buyer pays freight; CIF: the seller pays freight and insurance." /></div><select id="lc-term" class="m6-in" bind:value={lc.s.incoterm} onchange={() => lc.edit()}>{#each options.incoterms as t (t.code)}<option value={t.code}>{t.code} · {t.name}</option>{/each}</select>
						{#key lc.s.incoterm}<span class="hint bar-in">{termHelp} <a href="/guides/incoterms#term-{lc.s.incoterm}">Read more</a></span>{/key}</div>
					<div class="m6-row">
						<PortCombobox label="Origin port" tip="The port where the goods are loaded on the ship." optional bind:value={lc.s.originPort} onpick={() => lc.edit()} />
						<PortCombobox label="Destination port" tip="The port where the goods arrive. Duty, tax and local charges are worked out for this country." bind:value={lc.s.destinationPort} error={lc.errors.destinationPort} onpick={() => lc.edit()} />
					</div>
					<div class="m6-row">
						<div class="m6-f"><div class="m6-lr"><label for="lc-ct">Container type <span class="note">(optional)</span></label><InfoTip label="Container type" text="Used to estimate how many containers your quantity needs." /></div><select id="lc-ct" class="m6-in" bind:value={lc.s.containerType} onchange={() => lc.edit()}><option value="">Not set</option>{#each options.containers as c (c.code)}<option value={c.code}>{c.label}</option>{/each}</select></div>
						<MoneyField label="Number of containers" tip="How many containers will carry the goods. Needed when freight is quoted per container." bind:value={lc.s.containers} error={lc.errors.containers} onedit={() => lc.edit()} hint={lc.result?.containers ? `${lc.result.containers} ${lc.result.containers === 1 ? 'container' : 'containers'} needed` : undefined} action={lc.result?.containers && lc.s.freightMode === 'per_container' ? { label: 'Use this number', run: () => { lc.s.containers = String(lc.result?.containers ?? ''); lc.edit(); } } : null} />
					</div>
					<div>
						<MoneyField label="Freight cost" tip="Sea or air freight charged to move the goods from the origin port to the destination port." bind:value={lc.s.freight} currency={lc.s.freightCurrency} currencies={options.currencies} error={lc.errors.freight} disabled={!lc.active.freight} hint={lc.active.freight ? undefined : `Included in the supplier price with ${lc.s.incoterm}`} onedit={() => lc.edit()} oncurrency={(c) => { lc.s.freightCurrency = c; lc.edit(); }} />
						<fieldset style="border:0;padding:0;margin:6px 0 0;display:flex;gap:14px" disabled={!lc.active.freight}><legend class="vh">Freight is</legend>
							<label><input type="radio" bind:group={lc.s.freightMode} value="total" onchange={() => lc.edit()} /> Total</label><label><input type="radio" bind:group={lc.s.freightMode} value="per_container" onchange={() => lc.edit()} /> Per container</label></fieldset>
					</div>
					<div class="m6-row">
						<MoneyField label="Insurance (% of value)" tip="Cargo insurance as a percentage of goods value plus freight. 0.3% is a common default." percent bind:value={lc.s.insurancePct} suffix="%" error={lc.errors.insurancePct} disabled={!lc.active.insurance} hint={lc.active.insurance ? (lc.s.insurancePct === '0.3' ? 'Default. Of goods plus freight' : 'Of goods plus freight') : `Included in the supplier price with ${lc.s.incoterm}`} onedit={() => lc.edit()} />
						<MoneyField label="Local charges (port, handling)" tip="Port fees, terminal handling, customs clearance and delivery charges paid at the destination." bind:value={lc.s.localCharges} currency={lc.s.localCurrency} currencies={options.currencies} error={lc.errors.localCharges} disabled={!lc.active.local} hint={lc.active.local ? undefined : 'Included in the supplier price'} onedit={() => lc.edit()} oncurrency={(c) => { lc.s.localCurrency = c; lc.edit(); }} />
					</div>
				</section>

				<section class="card m6-sec" aria-labelledby="c3"><h2 id="c3">Duty and tax</h2>
					<div class="m6-row">
						<MoneyField label="Import duty rate" tip="Customs duty charged by the destination country. Leave empty to use the rate from the tariff for your HS code." percent bind:value={lc.s.dutyPct} suffix="%" placeholder={dutyHint ?? 'From the tariff'} error={lc.errors.dutyPct} disabled={!lc.active.duty} hint={lc.active.duty ? undefined : 'Included in the supplier price'} onedit={() => lc.edit()} action={lc.s.dutyPct ? { label: 'Reset to tariff', run: () => { lc.s.dutyPct = ''; lc.edit(); } } : null} />
						<MoneyField label="VAT / sales tax rate" tip="VAT or sales tax charged on import. Leave empty to use the standard rate for the destination country." percent bind:value={lc.s.taxPct} suffix="%" placeholder={taxHint ?? 'From the tariff'} error={lc.errors.taxPct} disabled={!lc.active.tax} hint={lc.active.tax ? undefined : 'Included in the supplier price'} onedit={() => lc.edit()} action={lc.s.taxPct ? { label: 'Reset to tariff', run: () => { lc.s.taxPct = ''; lc.edit(); } } : null} />
					</div>
					{#if lc.basis}<p class="note">Customs value is worked out on the {lc.basis} basis.</p>{/if}
					<div class="m6-f"><div class="m6-lr"><label for="lc-show">Show result in</label><InfoTip label="Show result in" text="The currency used for the final landed cost. Rates are converted using the latest saved exchange rates." /></div><Select id="lc-show" fill label="Show result in" bind:value={lc.s.showIn} onchange={() => lc.edit()} options={options.currencies.map((c): [string, string] => [c, c])} /></div>
				</section>
				<Button variant="text" onclick={reset}>Reset the form</Button>
			</form>

			<aside class="res" id="result" aria-label="Result">
				<div class="card" style="padding:20px">
					{#if lc.result}
						<CostBreakdown result={lc.result} s={lc.s} active={lc.active} {busy} version={lc.version} destination={lc.s.destinationPort?.name ?? 'your port'} />
					{:else if lc.status === 'loading'}
						<div class="m6-skel" aria-hidden="true"></div><p class="note" role="status">Calculating…</p>
					{:else}
						<p class="muted">Fill in the quantity, price, term and destination to see the cost.</p>
					{/if}
					{#if lc.status === 'error' && lc.failure}
						<div style="margin-top:12px"><Alert variant="error">{lc.failure.status === 429 ? waitText(lc.failure) : calcErrorText(lc.failure.code, lc.failure.message)}{#if lc.failure.requestId} <span class="note">Reference: {lc.failure.requestId}</span>{/if}</Alert><div style="margin-top:8px"><Button variant="outline" size="sm" onclick={() => lc.retry()}>Try again</Button></div></div>
					{/if}
					<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:14px">
						<Button loading={rfqBusy} disabled={!lc.result || !lc.built.payload} onclick={rfq}>Post an RFQ with these numbers</Button>
						{#if !data.signedIn || canSave}<Button variant="outline" disabled={!lc.built.payload} onclick={openSave}>Save estimate</Button>{/if}
					</div>
				</div>
				<EstimatesPanel signedIn={data.signedIn} items={estimates} {canDelete} onopen={openEstimate} ondelete={removeEstimate} next={here} />
			</aside>
		</div>

		{#if lc.result}
			<div class="m6-sticky"><div><div class="note">Total</div><b>{lc.result.currency} {lc.result.total}</b></div><a class="btn btn-p btn-sm" href="#result">See breakdown</a></div>
		{/if}

		<section style="margin-top:40px" aria-labelledby="how-h">
			<h2 id="how-h">How it is calculated</h2>
			<p class="muted" style="max-width:70ch;margin:8px 0 16px">The server adds the goods price, freight and insurance, works out the customs value, then applies duty and tax. Terms where the seller pays for freight or insurance leave those lines out.</p>
			<h2>Common questions</h2>
			<Faq items={FAQS} />
		</section>
	{/if}
</div>

<HsPicker bind:open={pick} onpick={hsPicked} />
<Dialog bind:open={saving} title="Save this estimate" busy={saveBusy}>
	<div class="m6-f" style="padding:0 4px"><label for="est-n">Name</label><input id="est-n" class="m6-in" bind:value={saveName} maxlength="80" dir="auto" onkeydown={(e) => e.key === 'Enter' && save()} />{#if saveErr}<span class="err" role="alert">{saveErr}</span>{/if}</div>
	<div style="display:flex;gap:8px;justify-content:flex-end;padding:8px 4px"><Button variant="outline" disabled={saveBusy} onclick={() => (saving = false)}>Cancel</Button><Button loading={saveBusy} onclick={save}>Save</Button></div>
</Dialog>
<Dialog bind:open={resetAsk} title="Reset the form?">
	<p style="padding:0 4px">Everything you typed will be cleared.</p>
	<div style="display:flex;gap:8px;justify-content:flex-end;padding:8px 4px"><Button variant="outline" onclick={() => (resetAsk = false)}>Keep it</Button><Button onclick={doReset}>Reset</Button></div>
</Dialog>
