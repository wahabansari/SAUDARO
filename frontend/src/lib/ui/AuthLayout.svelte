<script lang="ts">
	import type { Snippet } from 'svelte';
	import Logo from './Logo.svelte';
	import SealCheck from 'phosphor-svelte/lib/SealCheck';
	import Handshake from 'phosphor-svelte/lib/Handshake';
	import Truck from 'phosphor-svelte/lib/Truck';

	let { children, wide = false }: { children: Snippet; wide?: boolean } = $props();
	const points = [
		{ icon: SealCheck, title: 'Verified stores', text: 'Business documents reviewed by Saudaro' },
		{ icon: Handshake, title: 'One negotiation thread', text: 'Offers, files and terms stay together' },
		{ icon: Truck, title: 'Milestone tracking', text: 'Production to delivery' }
	];
</script>

<div class="split">
	<aside class="trust">
		<Logo />
		<div class="copy">
			<h2>Trade with verified partners, in one place.</h2>
			<p>Post RFQs, compare quotations, negotiate and follow every shipment.</p>
			<ul>
				{#each points as p (p.title)}
					<li>
						<span class="ic" aria-hidden="true"><p.icon size={22} weight="duotone" /></span>
						<span><strong>{p.title}</strong><small>{p.text}</small></span>
					</li>
				{/each}
			</ul>
		</div>
		<small class="copyright">© 2026 Saudaro</small>
	</aside>
	<main id="main" class="form-side">
		<div class="mobile-logo"><Logo /></div>
		<div class="card" class:wide>{@render children()}</div>
	</main>
</div>

<style>
	.split {
		display: grid;
		grid-template-columns: 1fr;
		min-height: 100dvh;
	}
	.trust {
		display: none;
	}
	.form-side {
		display: flex;
		flex-direction: column;
		align-items: center;
		justify-content: center;
		gap: 28px;
		padding: 32px 20px calc(32px + env(safe-area-inset-bottom));
	}
	.card {
		width: 100%;
		max-width: 400px;
		border: 0;
		box-shadow: none;
		background: transparent;
		padding: 0;
	}
	.card.wide {
		max-width: 520px;
	}
	@media (min-width: 720px) {
		.split {
			grid-template-columns: minmax(300px, 5fr) 7fr;
		}
		.mobile-logo {
			display: none;
		}
		.trust {
			display: flex;
			flex-direction: column;
			justify-content: center;
			position: relative;
			overflow: hidden;
			padding: 36px 36px 32px;
			background:
				radial-gradient(ellipse closest-side at 25% 15%, #b9d4fb 0%, transparent 100%),
				radial-gradient(ellipse 60% 45% at 85% 35%, #d9ccfa 0%, rgba(217, 204, 250, 0) 100%),
				radial-gradient(ellipse 70% 45% at 50% 95%, #dbe9fd 0%, rgba(219, 233, 253, 0) 100%), #f1eefd;
		}
	}
	.copy {
		display: flex;
		flex-direction: column;
		align-items: center;
		text-align: center;
		gap: 14px;
		margin: 0 auto;
	}
	h2 {
		font-size: 32px;
		line-height: 1.2;
		max-width: 18ch;
	}
	.copy > p {
		color: var(--muted);
		font-size: 15px;
		max-width: 38ch;
	}
	ul {
		list-style: none;
		text-align: left;
		width: 100%;
		margin: 12px 0 0;
		padding: 0;
		display: flex;
		flex-direction: column;
		gap: 10px;
		max-width: 360px;
	}
	li {
		display: flex;
		align-items: center;
		gap: 14px;
		padding: 12px 16px;
		background: var(--s0);
		border: 1px solid var(--line);
		border-radius: var(--r-lg);
	}
	.ic {
		color: var(--brand);
		display: grid;
	}
	li strong,
	li small {
		display: block;
	}
	li small {
		color: var(--muted);
		font-size: 12px;
	}
	.copyright {
		color: var(--muted);
	}
	@media (min-width: 720px) {
		.trust > :global(:first-child) {
			position: absolute;
			top: 36px;
			left: 36px;
		}
		.copyright {
			position: absolute;
			bottom: 32px;
			left: 36px;
		}
	}
</style>
