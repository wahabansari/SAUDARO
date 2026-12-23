<script lang="ts">
	import { goto } from '$app/navigation';
	import { onMount } from 'svelte';
	import { fade, fly } from 'svelte/transition';
	import LockKey from 'phosphor-svelte/lib/LockKey';
	import Scales from 'phosphor-svelte/lib/Scales';
	import Cookie from 'phosphor-svelte/lib/Cookie';
	import X from 'phosphor-svelte/lib/X';
	import { compare, gate, nextRelease, toasts } from '$lib/market/state.svelte';
	import { cookies } from '$lib/market/cookies.svelte';

	let { signedIn, version = 1 }: { signedIn: boolean; version?: number } = $props();
	onMount(() => cookies.init());

	const next = $derived(encodeURIComponent(gate.returnTo));
	function keys(e: KeyboardEvent) {
		if (e.key === 'Escape') {
			gate.open = false;
			nextRelease.open = false;
		}
	}
	// Moves focus into a dialog when it opens.
	function focusFirst(node: HTMLElement) {
		node.querySelector<HTMLElement>('a,button')?.focus();
	}
</script>

<svelte:window onkeydown={keys} />

{#if gate.open}
	<div class="ovb" transition:fade={{ duration: 180 }} onclick={() => (gate.open = false)} aria-hidden="true"></div>
	<div class="dlg" role="dialog" aria-modal="true" aria-labelledby="gate-t" transition:fly={{ y: 12, duration: 220 }} use:focusFirst>
		<button class="ibtn close" type="button" aria-label="Close" onclick={() => (gate.open = false)}><X size={16} aria-hidden="true" /></button>
		<span class="ico"><LockKey size={26} weight="duotone" aria-hidden="true" /></span>
		<h2 id="gate-t">Sign in to continue</h2>
		<p class="muted">You need an account {gate.reason}. It takes a minute and it is free for buyers.</p>
		<div class="col g10" style="width:100%">
			<a class="btn btn-p btn-lg w100" href="/login?next={next}">Sign in</a>
			<a class="btn btn-o btn-lg w100" href="/signup?next={next}">Create account</a>
			<button class="btn btn-t" type="button" onclick={() => (gate.open = false)}>Not now</button>
		</div>
	</div>
{/if}

{#if nextRelease.open}
	<div class="ovb" transition:fade={{ duration: 180 }} onclick={() => (nextRelease.open = false)} aria-hidden="true"></div>
	<div class="dlg" role="dialog" aria-modal="true" aria-labelledby="nr-t" transition:fly={{ y: 12, duration: 220 }} use:focusFirst>
		<span class="ico"><Scales size={26} weight="duotone" aria-hidden="true" /></span>
		<h2 id="nr-t">Opens in the next release</h2>
		<p class="muted">{nextRelease.what} is not available yet. Quotations, chat, samples and orders arrive in the next release.</p>
		<button class="btn btn-p w100" type="button" onclick={() => (nextRelease.open = false)}>Got it</button>
	</div>
{/if}

{#if compare.slugs.length > 0}
	<div class="tray" transition:fly={{ y: 80, duration: 220 }} style:bottom={cookies.shown ? '92px' : '0'}>
		<div class="wrap row sp">
			<div class="row g12">
				<b>Compare suppliers</b>
				<span class="row g8">
					{#each Array(4) as _, i (i)}
						{#if compare.slugs[i]}
							<span class="slot on">{compare.names[compare.slugs[i]] ?? compare.slugs[i]}
								<button type="button" aria-label="Remove" onclick={() => compare.remove(compare.slugs[i])}><X size={12} aria-hidden="true" /></button></span>
						{:else}<span class="slot"></span>{/if}
					{/each}
				</span>
			</div>
			<div class="row g8">
				<button class="btn btn-t btn-sm" type="button" onclick={() => compare.clear()}>Clear</button>
				<button class="btn btn-p btn-sm" type="button" disabled={compare.slugs.length < 2} onclick={() => goto(`/compare?stores=${compare.slugs.join(',')}`)}>Compare {compare.slugs.length}</button>
			</div>
		</div>
	</div>
{/if}

{#if cookies.shown}
	<div class="cookies" role="region" aria-label="Cookie choice" transition:fly={{ y: 80, duration: 240 }}>
		<div class="wrap row sp g24">
			<div class="row g12"><Cookie size={26} weight="duotone" aria-hidden="true" /><p class="sm">We use cookies to keep you signed in and to remember your currency. We count visits without cookies. No advertising cookies.</p></div>
			<div class="row g8">
				<button class="btn btn-o" type="button" onclick={() => cookies.save('necessary', signedIn, version)}>Necessary only</button>
				<button class="btn btn-p" type="button" onclick={() => cookies.save('all', signedIn, version)}>Accept all</button>
			</div>
		</div>
	</div>
{/if}

<div class="toasts" role="status" aria-live="polite">
	{#each toasts.items as t (t.id)}<div class="toast" transition:fly={{ x: 40, duration: 200 }}>{t.text}</div>{/each}
</div>

<style>
	.ovb {
		position: fixed;
		inset: 0;
		background: rgba(11, 27, 58, 0.4);
		z-index: 200;
	}
	.dlg {
		position: fixed;
		z-index: 210;
		left: 50%;
		top: 50%;
		translate: -50% -50%;
		width: min(420px, calc(100vw - 32px));
		background: #fff;
		border-radius: 18px;
		padding: 32px 28px 24px;
		display: flex;
		flex-direction: column;
		align-items: center;
		text-align: center;
		gap: 12px;
		box-shadow: 0 40px 80px -30px #0b1b3a88;
	}
	.dlg h2 {
		font-size: 22px;
	}
	.ico {
		width: 56px;
		height: 56px;
		border-radius: 16px;
		background: var(--tint);
		color: var(--brand);
		display: grid;
		place-items: center;
	}
	.close {
		position: absolute;
		right: 14px;
		top: 14px;
	}
	.tray {
		position: fixed;
		left: 0;
		right: 0;
		z-index: 90;
		background: #fff;
		border-top: 1px solid var(--line2);
		padding: 12px 0;
		box-shadow: 0 -12px 30px -18px #1a2b3c55;
	}
	.slot {
		min-width: 120px;
		height: 34px;
		border-radius: 999px;
		border: 1.5px dashed var(--line2);
		display: inline-flex;
		align-items: center;
		justify-content: space-between;
		gap: 6px;
		padding: 0 10px 0 14px;
		font-size: 13px;
	}
	.slot.on {
		border: 1px solid var(--tint-l);
		background: var(--tint);
		font-weight: 600;
	}
	.slot button {
		border: 0;
		background: none;
		cursor: pointer;
		display: grid;
	}
	.cookies {
		position: fixed;
		left: 0;
		right: 0;
		bottom: 0;
		z-index: 95;
		background: #fff;
		border-top: 1px solid var(--line2);
		padding: 16px 0;
		box-shadow: 0 -12px 30px -18px #1a2b3c55;
	}
	.toasts {
		position: fixed;
		right: 20px;
		bottom: 20px;
		z-index: 300;
		display: flex;
		flex-direction: column;
		gap: 8px;
	}
	.toast {
		background: var(--ink);
		color: #fff;
		padding: 12px 16px;
		border-radius: 12px;
		font-size: 13.5px;
		box-shadow: 0 16px 30px -16px #000a;
	}
	@media (max-width: 640px) {
		.tray .row.g12 > b,
		.tray .slot:not(.on) {
			display: none;
		}
		.cookies .wrap {
			flex-direction: column;
			align-items: stretch;
		}
	}
</style>
