<script lang="ts">
	import Logo from '$lib/ui/Logo.svelte';
	import { cookies } from '$lib/market/cookies.svelte';
</script>

<footer class="foot">
	<div class="mesh dk"><i></i><i></i><i></i></div>
	<div class="wrap" style="position:relative">
		<div class="cols">
			<div class="col g12" style="max-width:300px">
				<Logo />
				<p>Import and export, in one thread: post an RFQ, compare verified quotations, negotiate and track the shipment.</p>
			</div>
			<div><h4>Marketplace</h4><a href="/catalog">All products</a><a href="/board">RFQ board</a><a href="/stores">Verified stores</a><a href="/compare">Compare suppliers</a></div>
			<div><h4>Buyers</h4><a href="/rfqs/new">Post an RFQ</a><a href="/tools/landed-cost">Landed cost calculator</a><a href="/orders">Order tracking</a><a href="/trade-assurance">Trade assurance</a></div>
			<div><h4>Sellers</h4><a href="/sell">Open a store</a><a href="/trust/verification">Verification</a><a href="/pricing">Pricing and fees</a><a href="/seller/invite">Invite your buyers</a></div>
			<div><h4>Support</h4><a href="/help">Help centre</a><a href="/guides/incoterms">Incoterms 2020 guide</a><a href="/guides/glossary">Trade glossary</a><a href="/tools/hs-code-finder">HS code finder</a><a href="/contact">Contact support</a></div>
		</div>
		<div class="bot"><span>© {new Date().getFullYear()} Saudaro. Prices shown are indicative. A badge says documents were reviewed. It is not a guarantee.</span><span class="row g16"><a href="/safety-disputes">Safety and disputes</a><button type="button" class="linkbtn" onclick={() => cookies.reopen()}>Cookies</button></span></div>
	</div>
</footer>

<style>
	.linkbtn {
		display: block;
		background: none;
		border: 0;
		padding: 4px 0;
		font-size: 13.5px;
		color: rgba(255, 255, 255, 0.7);
		cursor: pointer;
		text-align: left;
	}
	.linkbtn:hover {
		color: #fff;
	}
	.bot a {
		display: inline;
		padding: 0;
		font-size: inherit;
	}
</style>
