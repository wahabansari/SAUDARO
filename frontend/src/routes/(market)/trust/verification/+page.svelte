<script lang="ts">
	import CaretRight from 'phosphor-svelte/lib/CaretRight';
	import Check from 'phosphor-svelte/lib/Check';
	import Warning from 'phosphor-svelte/lib/Warning';
	import Clock from 'phosphor-svelte/lib/Clock';
	import Meta from '$lib/ui/market/Meta.svelte';
	import { kindLabel } from '$lib/market/format';

	let { data } = $props();
	const info = $derived(data.info);
	const TYPES: Array<[string, string]> = [['manufacturer', 'Manufacturer'], ['trading', 'Trading company'], ['importer', 'Importer']];
	const CHECKS: Record<number, string[]> = {
		1: ['Email confirmed', 'Company name recorded'],
		2: ['Registration and tax number reviewed', 'Certificates checked and dated', 'Bank name matches company'],
		3: ['Facility visit or audit report', 'Capacity and equipment confirmed', 'Renewed every 12 months']
	};
	const STEPS: Array<[string, string]> = [['Apply', 'Create a store and submit your company details.'], ['Upload', 'Add registration, tax number, certificates and a bank letter.'], ['Review', 'Our team checks each paper by hand.'], ['Badge', 'Your store shows the badge and a deal passport.']];
	const TOC: Array<[string, string]> = [['levels', 'Levels'], ['process', 'How verification works'], ['needs', 'What you need'], ['meaning', 'What a badge means']];
	const tone = ['', '', 'n', 'b'];
	let on = $state('levels');
	const go = (id: string) => {
		on = id;
		document.getElementById(id)?.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
	};
</script>

<Meta title="Trust and verification" description="What each Saudaro verification badge means, what we check and what a badge does not promise." />

<div class="wrap">
	<div class="ph">
		<nav class="crumb" aria-label="Breadcrumb"><a href="/">Home</a><CaretRight size={13} aria-hidden="true" /><b>Verification</b></nav>
		<h1>Trust and verification</h1>
		<p class="lead">What the badges mean, what we check and what a badge does not promise.</p>
	</div>
</div>

<div class="wrap lay">
	<nav class="toc" aria-label="On this page"><b>On this page</b>{#each TOC as [id, l], i (id)}<a href="#{id}" class:on={on === id} onclick={(e) => { e.preventDefault(); go(id); }}><i>{i + 1}</i>{l}</a>{/each}</nav>
	<div class="col g40">
		<section id="levels"><h2>Levels</h2>
			<div class="grid3">
				{#each info.levels.filter((l) => l.level > 0) as l (l.level)}
					<div class="card pad24 col g12"><span class="tag {tone[l.level]}" style="align-self:flex-start">Level {l.level}</span><h3>{l.name}</h3><p class="muted sm">{l.meaning}</p>
						{#each CHECKS[l.level] ?? [] as c (c)}<span class="row g8 sm"><Check size={16} weight="bold" color="#18865a" aria-hidden="true" />{c}</span>{/each}
						{#if l.renewal}<span class="row g8 sm muted"><Clock size={16} aria-hidden="true" weight="duotone" />{l.renewal}</span>{/if}</div>
				{/each}
			</div>
		</section>

		<section id="process"><h2>How verification works</h2>
			<div class="grid4">{#each STEPS as [t, d], i (t)}<div class="card pad24 col g10"><span class="num">{i + 1}</span><h3>{t}</h3><p class="muted sm">{d}</p></div>{/each}</div>
		</section>

		<section id="needs"><h2>What you need</h2>
			<div class="card" style="overflow-x:auto"><table class="tbl"><thead><tr><th>Business type</th><th>You need for Level 2</th><th>Optional for Level 3</th></tr></thead><tbody>
				{#each TYPES as [k, l] (k)}{@const p = info.papers[k]}{#if p}<tr><td><b>{l}</b></td><td>{p.required_level_2.map(kindLabel).join(', ')}</td><td>{p.optional_level_3.map(kindLabel).join(', ') || '—'}</td></tr>{/if}{/each}
			</tbody></table></div>
			<p class="muted sm" style="margin-top:12px">Scans or photos are fine if every corner is visible and the text is readable.</p>
		</section>

		<section id="meaning"><h2>What a badge does and does not mean</h2>
			<div class="grid2">
				<div class="card pad24 col g10"><Warning size={22} weight="duotone" color="#c9791a" aria-hidden="true" /><h3>Not a guarantee of quality</h3><p class="muted sm">{info.note} Always request samples and consider an inspection before large orders.</p></div>
				<div class="card pad24 col g10"><Clock size={22} weight="duotone" color="#c9791a" aria-hidden="true" /><h3>Not forever</h3><p class="muted sm">Certificates expire. We re-check them, and a badge is removed if papers lapse.</p></div>
			</div>
			<div class="card pad24 col g8" style="margin-top:16px"><h3>If an application is not accepted</h3><p class="muted sm">We tell the seller which paper failed and why. Common reasons are expired certificates, names that do not match, unreadable scans and bank letters for another company. They can fix them and apply again at no cost.</p></div>
		</section>
	</div>
</div>

<section class="sec"><div class="wrap"><div class="ctab row sp g24 wrapf"><div class="mesh"><i></i><i></i><i></i></div><div class="col g8"><h2>Want a Verified badge?</h2><p class="muted">Submit your documents and our team reviews them.</p></div><a class="btn btn-p btn-lg" href="/sell">Apply as a seller</a></div></div></section>

<style>
	.lay {
		display: grid;
		grid-template-columns: 250px minmax(0, 1fr);
		gap: 56px;
		padding-top: 40px;
		padding-bottom: 40px;
		align-items: start;
	}
	.toc {
		position: sticky;
		top: 88px;
		display: flex;
		flex-direction: column;
		gap: 4px;
	}
	.toc a {
		display: flex;
		gap: 10px;
		align-items: center;
		padding: 8px 10px;
		border-radius: 10px;
		color: var(--muted);
		font-size: 14px;
	}
	.toc a.on {
		background: var(--tint);
		color: var(--brand);
		font-weight: 600;
	}
	.toc i {
		font-style: normal;
		font-size: 12px;
		width: 20px;
		height: 20px;
		border-radius: 50%;
		background: var(--s2);
		display: grid;
		place-items: center;
	}
	section {
		scroll-margin-top: 90px;
	}
	section h2 {
		font-size: 24px;
		margin-bottom: 16px;
	}
	.grid3 {
		display: grid;
		grid-template-columns: repeat(3, minmax(0, 1fr));
		gap: 16px;
	}
	.grid4 {
		display: grid;
		grid-template-columns: repeat(4, minmax(0, 1fr));
		gap: 16px;
	}
	.grid2 {
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: 16px;
	}
	.lay :global(.sm) { font-size: 15.5px; line-height: 1.6; }
	.lay :global(h3) { font-size: 19px; line-height: 1.3; }
	.lay :global(.card.pad24) { padding: 28px; }
	.lay :global(.tag) { font-size: 13px; height: 26px; }
	.lay :global(.tbl) { font-size: 15.5px; }
	.lay :global(.tbl th) { font-size: 13.5px; }
	.lay :global(.tbl td) { padding: 16px 20px; }
	.toc a { font-size: 15.5px; padding: 10px 12px; }
	.toc :global(b) { font-size: 12.5px; letter-spacing: 0.06em; text-transform: uppercase; color: var(--muted); padding: 0 12px 6px; }
	.num {
		width: 32px;
		height: 32px;
		border-radius: 50%;
		background: var(--tint);
		color: var(--brand);
		display: grid;
		place-items: center;
		font-weight: 700;
	}
	@media (max-width: 1024px) {
		.lay {
			grid-template-columns: 1fr;
			gap: 24px;
		}
		.toc {
			position: static;
			flex-direction: row;
			overflow-x: auto;
		}
		.toc b {
			display: none;
		}
		.toc a {
			white-space: nowrap;
		}
		.grid3,
		.grid4 {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}
	}
	@media (max-width: 640px) {
		.grid3,
		.grid4,
		.grid2 {
			grid-template-columns: 1fr;
		}
	}
</style>
