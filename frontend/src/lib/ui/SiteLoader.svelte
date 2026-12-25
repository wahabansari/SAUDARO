<script lang="ts">
	import { onMount } from 'svelte';
	import { navigating } from '$app/state';

	// First visit: a short splash with the logo while the app wakes up. Later page changes: a thin progress bar at the top.
	let ready = $state(false);
	onMount(() => {
		try {
			sessionStorage.setItem('sd-splash', '1');
		} catch {
			/* private mode: the splash simply shows again next time */
		}
		const t = setTimeout(() => (ready = true), 300);
		return () => clearTimeout(t);
	});
</script>

<noscript><style>.splash { display: none !important; }</style></noscript>
<div class="splash" class:gone={ready} aria-hidden={ready} role="status" aria-label="Loading Saudaro">
	<div class="mark">
		<svg viewBox="0 0 58 58" width="64" height="64" aria-hidden="true">
			<mask id="spl-mask" maskUnits="userSpaceOnUse" x="0" y="0" width="58" height="58">
				<rect width="58" height="58" fill="#fff" />
				<g transform="translate(-3 -3)" fill="#000" stroke="#000" stroke-width="1.6" stroke-linejoin="round">
					<path class="a1" d="M0 17.5H36V13L51.5 21L36 29V24.5H0Z" />
					<path class="a2" d="M64 39.5H28V35L12.5 43L28 51V46.5H64Z" />
				</g>
			</mask>
			<rect width="58" height="58" rx="15" fill="#2f6ad0" mask="url(#spl-mask)" />
		</svg>
		<span class="ring"></span>
	</div>
	<b>Saudaro</b>
	<i class="bar"></i>
</div>
{#if navigating.to && navigating.from?.url.pathname !== navigating.to.url.pathname && !(navigating.from?.url.pathname.startsWith('/account/') && navigating.to.url.pathname.startsWith('/account/')) && !(navigating.from?.url.pathname.startsWith('/chats') && navigating.to.url.pathname.startsWith('/chats'))}<div class="topbar-load" role="progressbar" aria-label="Loading page"><i></i></div>{/if}

<style>
	.splash {
		position: fixed;
		inset: 0;
		z-index: 1000;
		background: #fff;
		display: flex;
		flex-direction: column;
		align-items: center;
		justify-content: center;
		gap: 14px;
		transition: opacity 0.35s ease, visibility 0.35s;
		/* If scripts never start, the splash still leaves by itself. */
		animation: out 0.35s ease 2.5s forwards;
	}
	:global(html.no-splash) .splash {
		display: none;
	}
	.splash.gone {
		opacity: 0;
		visibility: hidden;
		pointer-events: none;
	}
	.splash b {
		font-size: 20px;
		letter-spacing: -0.015em;
		color: var(--ink);
	}
	.mark {
		position: relative;
		display: flex;
		animation: breathe 1.6s ease-in-out infinite;
	}
	.ring {
		position: absolute;
		inset: -10px;
		border-radius: 24px;
		border: 2px solid var(--brand);
		opacity: 0;
		animation: ping 1.6s ease-out infinite;
	}
	.a1 {
		animation: slide-r 1.4s ease-in-out infinite;
	}
	.a2 {
		animation: slide-l 1.4s ease-in-out infinite;
	}
	.bar {
		width: 120px;
		height: 3px;
		border-radius: 3px;
		background: var(--s2);
		overflow: hidden;
		position: relative;
	}
	.bar::after {
		content: '';
		position: absolute;
		inset: 0;
		width: 40%;
		background: var(--brand);
		border-radius: 3px;
		animation: run 1.1s ease-in-out infinite;
	}
	.topbar-load {
		position: fixed;
		left: 0;
		right: 0;
		top: 0;
		height: 3px;
		z-index: 999;
		overflow: hidden;
	}
	.topbar-load i {
		display: block;
		height: 100%;
		width: 40%;
		background: linear-gradient(90deg, #6c9be8, var(--brand));
		border-radius: 0 3px 3px 0;
		animation: run 1s ease-in-out infinite;
	}
	@keyframes run {
		from {
			transform: translateX(-100%);
		}
		to {
			transform: translateX(260%);
		}
	}
	@keyframes breathe {
		50% {
			transform: scale(1.06);
		}
	}
	@keyframes ping {
		0% {
			opacity: 0.5;
			transform: scale(0.85);
		}
		100% {
			opacity: 0;
			transform: scale(1.25);
		}
	}
	@keyframes slide-r {
		50% {
			transform: translateX(3px);
		}
	}
	@keyframes slide-l {
		50% {
			transform: translateX(-3px);
		}
	}
	@keyframes out {
		to {
			opacity: 0;
			visibility: hidden;
		}
	}
</style>
