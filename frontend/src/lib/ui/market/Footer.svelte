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
				<p>Import and export in one thread: find verified stores, compare quotations and follow every deal.</p>
			</div>
			<div><h4>Marketplace</h4><a href="/catalog">Browse listings</a><a href="/stores">Verified stores</a><a href="/compare">Compare suppliers</a></div>
			<div><h4>Trust</h4><a href="/trust/verification">How verification works</a><a href="/trust/verification#levels">Verification levels</a></div>
			<div><h4>Resources</h4><a href="/tools/hs-code-finder">HS code finder</a><a href="/tools/landed-cost">Landed cost calculator</a><a href="/guides/incoterms">Incoterms guide</a><a href="/guides/shipping-customs">Shipping and customs</a><a href="/guides/glossary">Trade glossary</a><a href="/how-it-works">How it works</a><a href="/trade-assurance">Trade assurance</a><a href="/safety-disputes">Safety and disputes</a></div>
			<div><h4>Help</h4><a href="/help">Help centre</a><a href="/faqs">FAQs</a><a href="/contact">Contact support</a></div>
			<div><h4>Account</h4><a href="/login">Sign in</a><a href="/signup">Create an account</a><a href="/forgot-password">Reset password</a></div>
			<div><h4>Legal</h4><button type="button" class="linkbtn" onclick={() => cookies.reopen()}>Cookie settings</button></div>
		</div>
		<div class="bot"><span>© {new Date().getFullYear()} Saudaro. Prices shown are indicative.</span><span>A badge says documents were reviewed. It is not a guarantee.</span></div>
	</div>
</footer>

<style>
	.linkbtn {
		display: block;
		background: none;
		border: 0;
		padding: 4px 0;
		font-size: 13.5px;
		color: var(--muted);
		cursor: pointer;
		text-align: left;
	}
	.linkbtn:hover {
		color: var(--brand);
	}
</style>
