<script lang="ts">
	import StateMessage from '$lib/ui/StateMessage.svelte';
	import MagnifyingGlass from 'phosphor-svelte/lib/MagnifyingGlass';
	import { goto } from '$app/navigation';
	import { page, navigating } from '$app/state';
	import Alert from '$lib/ui/Alert.svelte';
	import Button from '$lib/ui/Button.svelte';
	import Callout from '$lib/ui/m6/Callout.svelte';
	import Crumbs from '$lib/ui/m6/Crumbs.svelte';
	import Faq from '$lib/ui/m6/Faq.svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	import { gate, toasts } from '$lib/market/state.svelte';
	import { readFail } from '$lib/m6/api';
	import { dayText, showHs } from '$lib/m6/text';

	let { data } = $props();
	let q = $state('');
	$effect.pre(() => { q = data.q; });
	let hint = $state(false);
	const loading = $derived(Boolean(navigating.to && navigating.to.url.pathname === page.url.pathname));
	let busy = $state(false);
	let timer: ReturnType<typeof setTimeout> | undefined;
	const nameOf = (c: string) => data.countries.find((x) => x.country === c)?.name ?? c;
	const EXAMPLES = ['rice', 'jeans', 'surgical scissors'];
	const FAQS = [
		{ q: 'Is the HS code the same in every country?', a: `The first 6 digits are the same in every country${data.detail?.edition ? ` (${data.detail.edition})` : ''}. Countries add their own extra digits after that for national duty and statistics.` },
		{ q: 'Who decides the final code?', a: 'Customs decides. A code from this tool is a starting point. Confirm it with your customs agent before you ship.' },
		{ q: 'What if I cannot find my product?', a: 'Try a simpler word, such as rice or cotton, or search by the first digits of a code. You can also ask support for help.' }
	];

	function go(next: Record<string, string>, push = false) {
		const p = new URLSearchParams();
		const merged = { q: data.q, group: data.group, country: data.country, code: '', ...next };
		for (const [k, v] of Object.entries(merged)) if (v) p.set(k, v);
		void goto(`/tools/hs-code-finder${p.size ? `?${p}` : ''}`, { keepFocus: true, noScroll: true, replaceState: !push });
	}
	function type() {
		clearTimeout(timer);
		const t = q.trim();
		hint = t.length > 0 && t.length < 2;
		if (t.length === 1) return;
		timer = setTimeout(() => go({ q: t, code: '' }), 250);
	}
	function submit(e: SubmitEvent) { e.preventDefault(); clearTimeout(timer); const t = q.trim(); hint = t.length < 2; if (!hint) go({ q: t, code: '' }); }
	function example(w: string) { q = w; go({ q: w, code: '' }); }

	async function rfq() {
		if (!data.detail) return;
		busy = true;
		try {
			const res = await fetch('/api/v1/public/tools/prefills', { method: 'POST', headers: { origin: location.origin, 'content-type': 'application/json' }, body: JSON.stringify({ kind: 'rfq', hs_code: data.detail.code, ...(data.detail.parts[2]?.title ? { product_name: data.detail.parts[2].title.slice(0, 120) } : {}) }) });
			if (!res.ok) throw await readFail(res);
			const { token } = (await res.json()) as { token: string };
			if (!page.data.signedIn) gate.show('to post an RFQ');
			await goto(`/rfqs/new?prefill=${encodeURIComponent(token)}`);
		} catch { toasts.push('We could not start the RFQ. Please try again.'); } finally { busy = false; }
	}
</script>

<Meta title="HS code finder" description="Search a product in everyday words and find its HS code, with plain explanations and typical import duty with its checked date." noindex={data.hasQuery} />
<div class="wrap m6">
	<div class="ph">
	<Crumbs trail={[['Tools', '/tools/hs-code-finder']]} current="HS code finder" />
	<h1>HS code finder</h1>
	<p class="lead">Every product has an HS code. Customs uses it to decide the import duty. Type your product in everyday words and we will find the code.</p>
	<form class="m6-search hs-bar" role="search" onsubmit={submit}>
		<div class="box">
			<label class="vh" for="hs-q">Search a product</label>
			<input id="hs-q" type="search" inputmode="search" enterkeyhint="search" maxlength="80" placeholder="Search a product, for example basmati rice" bind:value={q} oninput={type} />
		</div>
		<div>
			<label class="vh" for="hs-c">Destination country</label>
			<select id="hs-c" class="m6-in" value={data.country} onchange={(e) => go({ country: e.currentTarget.value })}>{#each data.countries as c (c.country)}<option value={c.country}>Duty in {c.name}</option>{/each}</select>
		</div>
		<Button type="submit">Search</Button>
	</form>
	<ol class="hs-steps"><li><b>1</b>Type your product</li><li><b>2</b>Pick the closest code</li><li><b>3</b>See duty and use it in a quote or RFQ</li></ol>
	</div>
	<p class="note hs-note">Results are a guide, not customs advice. Confirm with your customs agent.</p>

	{#if data.missing}<div style="margin-top:12px"><Alert variant="warning">We could not find that code. Search for the product below.</Alert></div>{/if}

	{#if hint}<p class="note" role="status">Type at least 2 letters</p>{/if}

	{#if data.groups.length}
		<fieldset class="hs-groups"><legend>Narrow by product group</legend>
			<div class="m6-chips" role="radiogroup" aria-label="Product group">
				<label><input type="radio" name="grp" checked={!data.group} onchange={() => go({ group: '', code: '' })} />All</label>
				{#each data.groups as g (g.slug)}<label><input type="radio" name="grp" checked={data.group === g.slug} onchange={() => go({ group: g.slug, code: '' })} />{g.label}</label>{/each}
			</div>
		</fieldset>
	{/if}

	<div class="m6-hs hs-main">
		<section aria-labelledby="hs-res">
			{#if loading}
				<h2 id="hs-res">Searching…</h2>
				<div class="hs-grid">{#each [0, 1, 2, 3, 4, 5] as n (n)}<div class="hs-card"><i class="sk-i w40"></i><i class="sk-i"></i><i class="sk-i w70"></i></div>{/each}</div>
			{:else if data.q.length < 2 && !data.group}
				<h2 id="hs-res">Search a product in everyday words</h2>
				<p class="muted" style="margin:10px 0 14px">No idea what to type? Try one of these:</p>
				<div style="display:flex;gap:8px;flex-wrap:wrap">{#each EXAMPLES as w (w)}<Button variant="outline" size="sm" onclick={() => example(w)}>{w}</Button>{/each}</div>
			{:else if data.searchFailed}
				<Alert variant="error">We could not search now. <a href="/tools/hs-code-finder?q={encodeURIComponent(data.q)}">Try again</a>.</Alert>
			{:else if data.search}
				<h2 id="hs-res">{data.search.total} matching {data.search.total === 1 ? 'code' : 'codes'}</h2>
				<p class="note" aria-live="polite">{data.q ? `Showing results for "${data.q}"` : 'Showing codes in this product group'}</p>
				<div class="hs-grid">
					{#each data.search.items as h (h.code)}
						<div class="hs-card" class:sel={data.code === h.code}>
							<div class="top"><code>{showHs(h.code)}</code>{#if h.duty}<span class="duty">Duty {h.duty.pct}%</span>{:else}<span class="duty none">Duty: ask agent</span>{/if}</div>
							<b class="name">{h.description}</b>
							{#if h.plain_words}<p class="plain">{h.plain_words}</p>{/if}
							<p class="meta">{#if h.duty}in {nameOf(h.duty.country)} · checked {dayText(h.duty.checked_on)}{/if}{#if h.examples.length}{h.duty ? ' · ' : ''}e.g. {h.examples.slice(0, 2).join(', ')}{/if}</p>
							{#if data.code === h.code}<span class="m6-pill">Selected</span>{:else}<Button variant="outline" size="sm" onclick={() => go({ code: h.code }, true)}>Use this code</Button>{/if}
						</div>
					{:else}
						<StateMessage icon={MagnifyingGlass} title="No codes found" text="Try a simpler word like rice or cotton." />
					{/each}
				</div>
			{/if}
		</section>

		<aside>
			{#if data.detail}
				{@const d = data.detail}
				<div class="card m6-detail in" aria-labelledby="hs-d">
					<h2 id="hs-d" style="font-size:18px">Selected code <span class="m6-code">{showHs(d.code)}</span></h2>
					<div class="m6-reader" aria-label="How to read {showHs(d.code)}">
						{#each d.parts as p (p.level)}<div><b>{p.code}</b><span class="note">{p.level === 'chapter' ? 'Chapter' : p.level === 'heading' ? 'Heading' : 'Subheading'}</span><br />{p.title}</div>{/each}
					</div>
					{#if d.plain_words}<p>{d.plain_words}</p>{:else}<p class="note">No plain explanation yet.</p>{/if}
					<h3>Typical duty</h3>
					{#if d.duties.length}<ul style="padding-left:18px">{#each d.duties as u (u.country)}<li>{u.pct}% in {nameOf(u.country)} (checked {dayText(u.checked_on)}){#if u.note}<br /><span class="note">{u.note}</span>{/if}</li>{/each}</ul>{:else}<p class="note">No rate yet. Ask your customs agent.</p>{/if}
					{#if d.documents.length}<h3>Usually needed</h3><ul style="padding-left:18px">{#each d.documents as x (x)}<li>{x}</li>{/each}</ul>{/if}
					{#if d.checks.length}<h3>Often checked</h3><ul style="padding-left:18px">{#each d.checks as x (x)}<li>{x}</li>{/each}</ul>{/if}
					<p class="note">{d.national_digits_note}{#if d.edition} Edition: {d.edition}.{/if}</p>
					<div style="display:flex;gap:8px;flex-wrap:wrap">
						<Button href="/tools/landed-cost?hs={d.code}">Use in landed cost</Button>
						<Button variant="outline" loading={busy} onclick={rfq}>Use in a new RFQ</Button>
					</div>
				</div>
			{/if}
		</aside>
	</div>

	<section style="margin-top:40px" aria-labelledby="why-h">
		<h2 id="why-h">Why an HS code matters</h2>
		<p class="note">The first 6 digits are the same in every country{data.site?.editions.hs ? ` (${data.site.editions.hs})` : ''}.</p>
		<div class="m6-grid">
			<div class="m6-tile"><h3>It sets the duty</h3><p>Each code has its own import duty rate in each country.</p></div>
			<div class="m6-tile"><h3>It decides the papers</h3><p>Some codes need extra permits or certificates.</p></div>
			<div class="m6-tile"><h3>It avoids delays</h3><p>A wrong code can hold a shipment at the port.</p></div>
		</div>
		<h2 style="margin-top:28px">Common questions</h2>
		<Faq items={FAQS} />
		<Callout tone="info">Looking for the full cost? Use the <a href="/tools/landed-cost">landed cost calculator</a>.</Callout>
	</section>
</div>
