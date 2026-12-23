<script lang="ts">
	import Callout from '$lib/ui/m6/Callout.svelte';
	import GuideLayout from '$lib/ui/m6/GuideLayout.svelte';
	import Sec from '$lib/ui/m6/Sec.svelte';
	import SimpleTable from '$lib/ui/m6/SimpleTable.svelte';
	import Meta from '$lib/ui/market/Meta.svelte';

	let { data } = $props();
	const MATRIX = ['EXW', 'FCA', 'FOB', 'CFR', 'CIF', 'DAP', 'DDP'];
	const STAGES: Array<[string, string]> = [
		['packing_marking', 'Packing'], ['export_clearance', 'Export clearance'], ['loading_origin', 'Loading'], ['main_carriage', 'Main transport'],
		['insurance', 'Insurance'], ['import_clearance', 'Import clearance'], ['duty_and_tax', 'Duty and tax'], ['unloading_delivery', 'Delivery']
	];
	const sections = [
		{ id: 's-1', title: 'What an Incoterm is' }, { id: 's-2', title: 'Who pays for what' }, { id: 's-3', title: 'The 11 terms in plain words' },
		{ id: 's-4', title: 'How to choose' }, { id: 's-5', title: 'A worked example' }, { id: 's-6', title: 'Mistakes to avoid' }
	];
	const scenarios = [
		{ title: 'You want full control of transport', text: 'You have your own forwarder and want to collect the goods yourself.', terms: ['EXW', 'FCA'] },
		{ title: 'You buy by sea and arrange freight yourself', text: 'The seller loads the ship. You book freight and insurance from there.', terms: ['FOB'] },
		{ title: 'You want the seller to arrange the sea freight', text: 'The seller pays freight to your port. Risk still passes at loading.', terms: ['CFR', 'CIF'] },
		{ title: 'You want the goods delivered', text: 'The seller delivers to your door. With DDP the seller also pays duty and tax.', terms: ['DAP', 'DDP'] }
	];
	const matrix = $derived((data.terms ?? []).filter((t) => MATRIX.includes(t.code)).sort((a, b) => MATRIX.indexOf(a.code) - MATRIX.indexOf(b.code)));
	const edition = $derived(data.site?.editions.incoterms ?? 'the current edition');
</script>

<Meta title="Incoterms guide" description="Incoterms in plain words: who arranges and pays for transport, insurance, duty and tax in each trade term, with a table, examples and common mistakes." />
<GuideLayout
	title="Incoterms guide"
	lead="Trade terms say who does what and who pays for what between buyer and seller. This guide explains them without legal language."
	current="Incoterms guide"
	{sections}
	site={data.site}
	feedbackKey="guide:incoterms"
	more={[{ href: '/guides/shipping-customs', title: 'Shipping and customs', text: 'The journey from seller to buyer.' }, { href: '/guides/customs-documents', title: 'Customs documents', text: 'The papers a shipment needs.' }, { href: '/tools/landed-cost', title: 'Landed cost calculator', text: 'Add up the full cost.' }]}
	cta={{ title: 'See what a term costs you', text: 'Pick a term in the calculator and see which costs are added.', actions: [{ href: '/tools/landed-cost', label: 'Open the calculator' }, { href: '/guides/glossary', label: 'Trade glossary', ghost: true }] }}
>
	<Sec id="s-1" n={1} title="What an Incoterm is">
		<p>An Incoterm is a short code, such as FOB or DDP, that you write in a contract. It tells both sides who arranges transport, who pays for it, who clears customs and where the risk of loss moves from seller to buyer.</p>
		<Callout tone="info" title="Check the edition">
			{data.site?.incoterms_note ?? 'Incoterms are rules from the International Chamber of Commerce.'} The current rules are {edition}. Always write the term and the place in your contract.
		</Callout>
		<Callout tone="tip" title="Think of a relay race"><span>The seller carries the goods to a handover point. After that the buyer runs. The term decides where the baton is passed.</span></Callout>
	</Sec>

	<Sec id="s-2" n={2} title="Who pays for what">
		{#if data.terms === null}
			<Callout tone="warning">The table is not available now. Please try again in a minute.</Callout>
		{:else}
			<div class="m6-tw" role="region" aria-label="Who pays for what, by term" tabindex="0">
				<table>
					<caption class="vh">Who pays for each stage, by trade term. S means the seller, B means the buyer.</caption>
					<thead><tr><th scope="col">Term</th>{#each STAGES as [, label] (label)}<th scope="col">{label}</th>{/each}</tr></thead>
					<tbody>
						{#each matrix as t (t.code)}
							<tr>
								<th scope="row">{t.code}</th>
								{#each STAGES as [key, label] (key)}
									{@const who = t.stages[key]}
									<td class={who === 'seller' ? 's' : 'b'} title={who === 'seller' ? 'Seller pays' : 'Buyer pays'}>
										{who === 'seller' ? 'S' : 'B'}<span class="vh">{who === 'seller' ? 'Seller pays' : 'Buyer pays'} for {label}</span>
									</td>
								{/each}
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
			<p class="note">S is the seller, B is the buyer. Colour is never the only sign.</p>
		{/if}
	</Sec>

	<Sec id="s-3" n={3} title="The 11 terms in plain words">
		{#if data.terms === null}
			<Callout tone="warning">The list is not available now. Please try again in a minute.</Callout>
		{:else}
			<div class="m6-grid">
				{#each data.terms as t (t.code)}
					<div class="m6-tile" id="term-{t.code}" style="scroll-margin-top:90px">
						<h3>{t.code} <span class="note">{t.name}</span></h3>
						<p>{t.summary}</p>
						<p><b>Good for:</b> {t.good_for}</p>
						<p class="note">Risk passes: {t.risk_passes}{#if t.sea_only} · Sea and inland waterway only{/if}</p>
					</div>
				{/each}
			</div>
		{/if}
	</Sec>

	<Sec id="s-4" n={4} title="How to choose">
		<div class="m6-grid two">
			{#each scenarios as s (s.title)}
				<div class="m6-tile">
					<h3>{s.title}</h3><p>{s.text}</p>
					<div style="display:flex;gap:6px">{#each s.terms as c (c)}<a class="m6-pill" href="#term-{c}">{c}</a>{/each}</div>
				</div>
			{/each}
		</div>
	</Sec>

	<Sec id="s-5" n={5} title="A worked example">
		<p class="note">Example numbers, not a quote.</p>
		<SimpleTable
			caption="Example: the same goods under two terms"
			head={['Line', 'FOB (buyer arranges freight)', 'CIF (seller arranges freight)']}
			rows={[['Price of goods', 'Lower', 'Higher'], ['Freight', 'Buyer books and pays', 'Included in the price'], ['Insurance', 'Buyer arranges', 'Included in the price'], ['Import duty and tax', 'Buyer', 'Buyer'], ['Where risk passes', 'On the ship at origin', 'On the ship at origin']]}
		/>
		<p>The total cost can be the same. What changes is who handles each part and who carries the risk on the way. Use the calculator to compare quotations on the same basis.</p>
	</Sec>

	<Sec id="s-6" n={6} title="Mistakes to avoid">
		<ul>
			<li>Writing only the term and no place. Always write both, for example FOB Karachi.</li>
			<li>Comparing a CIF price with a FOB price as if they were equal.</li>
			<li>Using a sea term such as FOB for goods that travel in a container by road or air. Use FCA instead.</li>
			<li>Forgetting that duty and tax still apply unless the term is DDP.</li>
		</ul>
	</Sec>
</GuideLayout>
