<script lang="ts">
	import Logo from '$lib/ui/Logo.svelte';
	import ShieldCheck from 'phosphor-svelte/lib/ShieldCheck';
	import { cookies } from '$lib/market/cookies.svelte';

	const COLS: Array<{ title: string; links: Array<[string, string]> }> = [
		{ title: 'Marketplace', links: [['/catalog', 'All products'], ['/stores', 'Verified stores'], ['/board', 'RFQ board'], ['/compare', 'Compare suppliers']] },
		{ title: 'For buyers', links: [['/rfqs/new', 'Post an RFQ'], ['/tools/landed-cost', 'Landed cost calculator'], ['/orders', 'Order tracking'], ['/trade-assurance', 'Trade assurance']] },
		{ title: 'For sellers', links: [['/sell', 'Open a store'], ['/trust/verification', 'Verification'], ['/pricing', 'Pricing and fees'], ['/seller/invite', 'Invite your buyers']] },
		{ title: 'Support', links: [['/help', 'Help centre'], ['/guides/incoterms', 'Incoterms 2020 guide'], ['/tools/hs-code-finder', 'HS code finder'], ['/contact', 'Contact support']] }
	];
</script>

<footer class="site-foot">
	<div class="wrap">
		<div class="sf-grid">
			<div class="sf-brand">
				<Logo />
				<p>Import and export in one thread: post an RFQ, compare verified quotations, negotiate and track the shipment.</p>
				<span class="sf-badge"><ShieldCheck size={16} weight="duotone" aria-hidden="true" /> Every store is document-checked</span>
			</div>
			{#each COLS as col (col.title)}
				<nav aria-label={col.title}>
					<h4>{col.title}</h4>
					<ul>{#each col.links as [href, label] (href)}<li><a {href}>{label}</a></li>{/each}</ul>
				</nav>
			{/each}
		</div>
		<div class="sf-bot">
			<p>© {new Date().getFullYear()} Saudaro. Prices shown are indicative. A badge says documents were reviewed. It is not a guarantee.</p>
			<ul>
				<li><a href="/safety-disputes">Safety and disputes</a></li>
				<li><a href="/faqs">FAQs</a></li>
				<li><button type="button" onclick={() => cookies.reopen()}>Cookies</button></li>
			</ul>
		</div>
	</div>
</footer>

<style>
	.site-foot {
		background: linear-gradient(160deg, #0b1b3a 0%, #0f2552 100%);
		color: rgba(255, 255, 255, 0.72);
		padding: 72px 0 32px;
	}
	.sf-grid {
		display: grid;
		grid-template-columns: minmax(240px, 1.5fr) repeat(4, minmax(0, 1fr));
		gap: 48px 56px;
	}
	.sf-brand {
		display: flex;
		flex-direction: column;
		gap: 18px;
		max-width: 320px;
	}
	.sf-brand :global(.logo) {
		color: #fff;
	}
	.sf-brand p {
		font-size: 14px;
		line-height: 1.65;
		color: rgba(255, 255, 255, 0.68);
	}
	.sf-badge {
		display: inline-flex;
		align-items: center;
		gap: 8px;
		align-self: flex-start;
		padding: 7px 12px;
		border-radius: 999px;
		background: rgba(255, 255, 255, 0.08);
		font-size: 12.5px;
		color: rgba(255, 255, 255, 0.85);
	}
	h4 {
		margin: 0 0 20px;
		font-size: 12px;
		font-weight: 600;
		letter-spacing: 0.08em;
		text-transform: uppercase;
		color: rgba(255, 255, 255, 0.5);
	}
	ul {
		list-style: none;
		margin: 0;
		padding: 0;
	}
	nav li + li {
		margin-top: 14px;
	}
	nav a,
	.sf-bot a,
	.sf-bot button {
		color: rgba(255, 255, 255, 0.78);
		font-size: 14px;
		transition: color 0.18s ease, transform 0.22s ease;
		display: inline-block;
	}
	nav a:hover,
	.sf-bot a:hover,
	.sf-bot button:hover {
		color: #fff;
		text-decoration: none;
	}
	nav a:hover {
		transform: translateX(3px);
	}
	.sf-bot {
		display: flex;
		justify-content: space-between;
		align-items: center;
		gap: 24px;
		margin-top: 64px;
		padding-top: 24px;
		border-top: 1px solid rgba(255, 255, 255, 0.12);
	}
	.sf-bot p {
		font-size: 12.5px;
		line-height: 1.6;
		color: rgba(255, 255, 255, 0.55);
		max-width: 640px;
	}
	.sf-bot ul {
		display: flex;
		gap: 24px;
		flex: none;
	}
	.sf-bot button {
		background: none;
		border: 0;
		padding: 0;
		cursor: pointer;
		font: inherit;
		font-size: 14px;
	}
	@media (max-width: 1024px) {
		.sf-grid {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}
		.sf-brand {
			grid-column: 1 / -1;
			max-width: 480px;
		}
	}
	@media (max-width: 640px) {
		.site-foot {
			padding: 48px 0 24px;
		}
		.sf-bot {
			flex-direction: column;
			align-items: flex-start;
			margin-top: 40px;
		}
	}
</style>
