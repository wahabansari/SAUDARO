<script lang="ts">
	import { stack, kindOf, NOTICE_TITLE } from '$lib/ui/stack';
	import WarningCircle from 'phosphor-svelte/lib/WarningCircle';
	import CheckCircle from 'phosphor-svelte/lib/CheckCircle';
	import { goto } from '$app/navigation';
	import { onMount } from 'svelte';
	import { fly } from 'svelte/transition';
	import Cookie from 'phosphor-svelte/lib/Cookie';
	import X from 'phosphor-svelte/lib/X';
	import { compare, gate, nextRelease, toasts } from '$lib/market/state.svelte';
	import { cookies } from '$lib/market/cookies.svelte';
	import CompareDialog from './CompareDialog.svelte';
	import Dialog from '$lib/ui/rfq/Dialog.svelte';

	let { signedIn, version = 1 }: { signedIn: boolean; version?: number } = $props();
	onMount(() => cookies.init());

	const next = $derived(encodeURIComponent(gate.returnTo));
</script>

<Dialog bind:open={gate.open} title="Sign in to continue">
	<div class="body">
		<p class="muted">You need an account {gate.reason}. It takes a minute and it is free for buyers.</p>
	</div>
	<footer>
		<button class="btn btn-t" type="button" onclick={() => (gate.open = false)}>Not now</button>
		<a class="btn btn-o" href="/signup?next={next}">Create account</a>
		<a class="btn btn-p" href="/login?next={next}">Sign in</a>
	</footer>
</Dialog>

<Dialog bind:open={nextRelease.open} title="Opens in the next release">
	<div class="body"><p class="muted">{nextRelease.what} is not available yet. Quotations, chat, samples and orders arrive in the next release.</p></div>
	<footer><button class="btn btn-p" type="button" onclick={() => (nextRelease.open = false)}>Got it</button></footer>
</Dialog>

<CompareDialog {signedIn} />

{#if compare.slugs.length > 0}
	<div class="tray" transition:fly={{ y: 80, duration: 220 }} style:bottom={cookies.shown ? '92px' : '0'}>
		<div class="wrap row sp">
			<div class="row g12">
				<b>Compare suppliers</b>
				<span class="row g8">
					{#each Array(4) as _, i (i)}
						{#if compare.slugs[i]}
							<span class="slot on">{compare.names[compare.slugs[i]] ?? compare.slugs[i]}
								<button type="button" aria-label="Remove" onclick={() => compare.remove(compare.slugs[i])}><X size={12} aria-hidden="true" weight="duotone" /></button></span>
						{:else}<span class="slot"></span>{/if}
					{/each}
				</span>
			</div>
			<div class="row g8">
				<button class="btn btn-t btn-sm" type="button" onclick={() => compare.clear()}>Clear</button>
				<button class="btn btn-p btn-sm" type="button" disabled={compare.slugs.length < 2} onclick={() => (compare.open = true)}>Compare {compare.slugs.length}</button>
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

{#each toasts.items as t (t.id)}
	{@const k = kindOf(t.text)}
	<div use:stack class="nt {k}" role="status">
		<span class="nt-ic" aria-hidden="true">{#if k === 'error'}<WarningCircle size={22} weight="fill" />{:else}<CheckCircle size={22} weight="fill" />{/if}</span>
		<div class="nt-b"><b>{NOTICE_TITLE[k]}</b><div>{t.text}</div></div>
		<i class="nt-t" style="animation-duration:4000ms"></i>
	</div>
{/each}

<style>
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
