<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import CaretDown from 'phosphor-svelte/lib/CaretDown';
	import MagnifyingGlass from 'phosphor-svelte/lib/MagnifyingGlass';
	import Storefront from 'phosphor-svelte/lib/Storefront';
	import SealCheck from 'phosphor-svelte/lib/SealCheck';
	import Scales from 'phosphor-svelte/lib/Scales';
	import Globe from 'phosphor-svelte/lib/Globe';
	import FileText from 'phosphor-svelte/lib/FileText';
	import List from 'phosphor-svelte/lib/List';
	import X from 'phosphor-svelte/lib/X';
	import ChatCircle from 'phosphor-svelte/lib/ChatCircle';
	import Bell from 'phosphor-svelte/lib/Bell';
	import { live } from '$lib/chat/live.svelte';
	import Logo from '$lib/ui/Logo.svelte';
	import { currency, gate } from '$lib/market/state.svelte';
	import type { CategoryNode } from '$lib/market/types';

	let { signedIn, categories }: { signedIn: boolean; categories: CategoryNode[] } = $props();
	const CURRENCIES: Array<[string, string]> = [
		['USD', 'US dollar'], ['EUR', 'Euro'], ['GBP', 'British pound'], ['AED', 'UAE dirham'],
		['PKR', 'Pakistani rupee'], ['INR', 'Indian rupee'], ['CNY', 'Chinese yuan'], ['JPY', 'Japanese yen']
	];
	let q = $state(page.url.searchParams.get('q') ?? '');
	let cat = $state('');
	let menu = $state(false);
	const path = $derived(page.url.pathname);

	function search(e: SubmitEvent) {
		e.preventDefault();
		const p = new URLSearchParams();
		if (q.trim().length >= 2) p.set('q', q.trim());
		void goto(`${cat ? `/catalog/${cat}` : '/catalog'}${p.size ? `?${p}` : ''}`);
		menu = false;
	}
	function rfq(e: MouseEvent) {
		if (!signedIn) {
			e.preventDefault();
			gate.show('to post an RFQ');
		}
	}
</script>

<header class="head">
	<div class="wrap">
		<Logo />
		<nav class="mnav" aria-label="Primary" class:open={menu}>
			<div class="dd">
				<a href="/catalog" class="hasdd" class:on={path.startsWith('/catalog') || path.startsWith('/categories')}>Marketplace <CaretDown size={14} aria-hidden="true" /></a>
				<div class="menu">
					<div class="mega" style="grid-template-columns:1fr 1fr 260px">
						<div class="mcol">
							<div class="mh">Find</div>
							<a href="/catalog" class="mi"><span class="mic"><Storefront size={20} weight="duotone" aria-hidden="true" /></span><span><b>Browse listings</b><small>Products from verified stores</small></span></a>
							<a href="/stores" class="mi"><span class="mic"><SealCheck size={20} weight="duotone" aria-hidden="true" /></span><span><b>Verified stores</b><small>Documents and shipping record</small></span></a>
							<a href="/compare" class="mi"><span class="mic"><Scales size={20} weight="duotone" aria-hidden="true" /></span><span><b>Compare suppliers</b><small>Side by side</small></span></a>
						</div>
						<div class="mcol">
							<div class="mh">Trust</div>
							<a href="/trust/verification" class="mi"><span class="mic"><SealCheck size={20} weight="duotone" aria-hidden="true" /></span><span><b>How verification works</b><small>Levels and what each checks</small></span></a>
							<a href="/stores" class="mi"><span class="mic"><FileText size={20} weight="duotone" aria-hidden="true" /></span><span><b>Deal passports</b><small>What a store did, not what it says</small></span></a>
						</div>
						<div class="mfeat">
							<b style="font-size:15px">Popular categories</b>
							<div class="chips">{#each categories.slice(0, 6) as c (c.slug)}<a href="/catalog/{c.slug}">{c.name}</a>{/each}</div>
							<div class="row g8 sm" style="margin-top:auto;color:var(--ink2)"><SealCheck size={16} weight="duotone" aria-hidden="true" />Every badge is document-checked</div>
						</div>
					</div>
				</div>
			</div>
			<div class="dd">
				<a href="/help" class="hasdd" class:on={path.startsWith('/help') || path.startsWith('/guides') || path.startsWith('/tools') || path.startsWith('/faqs')}>Resources <CaretDown size={14} aria-hidden="true" /></a>
				<div class="menu">
					<div class="mega" style="grid-template-columns:1fr 1fr">
						<div class="mcol">
							<div class="mh">Tools</div>
							<a href="/tools/hs-code-finder" class="mi" aria-current={path.startsWith('/tools/hs') ? 'page' : undefined}><span class="mic"><MagnifyingGlass size={20} weight="duotone" aria-hidden="true" /></span><span><b>HS code finder</b><small>Find the customs code</small></span></a>
							<a href="/tools/landed-cost" class="mi" aria-current={path.startsWith('/tools/landed') ? 'page' : undefined}><span class="mic"><Scales size={20} weight="duotone" aria-hidden="true" /></span><span><b>Landed cost calculator</b><small>Freight, duty and tax</small></span></a>
						</div>
						<div class="mcol">
							<div class="mh">Learn</div>
							<a href="/guides/incoterms" class="mi"><span class="mic"><Globe size={20} weight="duotone" aria-hidden="true" /></span><span><b>Incoterms guide</b><small>Who pays for what</small></span></a>
							<a href="/guides/shipping-customs" class="mi"><span class="mic"><FileText size={20} weight="duotone" aria-hidden="true" /></span><span><b>Shipping and customs</b><small>Guides, documents, glossary</small></span></a>
							<a href="/help" class="mi"><span class="mic"><ChatCircle size={20} weight="duotone" aria-hidden="true" /></span><span><b>Help centre</b><small>Articles, FAQs, contact</small></span></a>
						</div>
					</div>
				</div>
			</div>
			<a href="/board" class:on={path.startsWith('/board')}>RFQ board</a>
			{#if signedIn}<a href="/rfqs" class:on={path.startsWith('/rfqs') || path.startsWith('/seller')}>My RFQs{#if live.unread.rfqs_awaiting}<span class="dot-n" aria-label="{live.unread.rfqs_awaiting} RFQs with quotations to review">{live.unread.rfqs_awaiting}</span>{/if}</a>
			<a href="/negotiations" class:on={path.startsWith('/negotiations') || path.startsWith('/samples')}>Negotiations</a>
			<a href="/orders" class:on={path.startsWith('/orders') || path.startsWith('/disputes')}>Orders</a>
			<a href="/invoices" class:on={path.startsWith('/invoices')}>Invoices</a>{/if}
			<a href="/stores" class:on={path.startsWith('/stores') || path.startsWith('/s/')}>Stores</a>
			<a href="/trust/verification" class:on={path.startsWith('/trust')}>Verification</a>
			<a href="/compare" class:on={path.startsWith('/compare')}>Compare</a>
		</nav>
		<form class="search hs" role="search" onsubmit={search}>
			<label class="cat">
				<span class="sr-only">Category</span>
				<select bind:value={cat} aria-label="Category">
					<option value="">All</option>
					{#each categories as c (c.slug)}<option value={c.slug}>{c.name}</option>{/each}
				</select>
			</label>
			<input type="search" bind:value={q} placeholder="Search products" aria-label="Search products" maxlength="80" />
			<button class="go" type="submit" aria-label="Search"><MagnifyingGlass size={18} weight="bold" aria-hidden="true" /></button>
		</form>
		<div class="hact">
			<div class="cur" tabindex="-1">
				<button class="curb" type="button" aria-haspopup="true"><Globe size={16} weight="duotone" aria-hidden="true" /><span class="curcode">{currency.code}</span><CaretDown size={13} aria-hidden="true" /></button>
				<div class="curm">
					<div class="curp">
						<div class="cuh">Show prices in</div>
						{#each CURRENCIES as [code, name] (code)}
							<button type="button" class="curi" class:on={currency.code === code} onclick={(e) => { currency.set(code, signedIn); (e.currentTarget as HTMLElement).blur(); }}><b>{code}</b><span>{name}</span></button>
						{/each}
						<div class="cuf">Rates are indicative. Deals, invoices and payments always use the currency agreed in the deal.{#if !signedIn} <a href="/login?next={encodeURIComponent(path)}">Sign in to save a default</a>.{/if}</div>
					</div>
				</div>
			</div>
			<a class="btn btn-o hide-sm" href="/rfqs/new" onclick={rfq}>Post RFQ</a>
			{#if signedIn}
				<a class="ibtn hb" href="/chats" aria-label="Chats{live.unread.threads ? `, ${live.unread.threads} unread` : ''}"><ChatCircle size={18} aria-hidden="true" />{#if live.unread.threads}<span class="dot-n">{live.unread.threads > 99 ? '99+' : live.unread.threads}</span>{/if}</a>
				<a class="ibtn hb" href="/notifications" aria-label="Notifications{live.unread.notifications ? `, ${live.unread.notifications} unread` : ''}"><Bell size={18} aria-hidden="true" />{#if live.unread.notifications}<span class="dot-n">{live.unread.notifications > 99 ? '99+' : live.unread.notifications}</span>{/if}</a>
				<a class="btn btn-t hide-sm" href="/sell">Sell</a>
				<a class="btn btn-p" href="/account/profile">Account</a>
			{:else}
				<a class="btn btn-t hide-sm" href="/login?next={encodeURIComponent(path + page.url.search)}">Sign in</a>
				<a class="btn btn-p" href="/signup">Join free</a>
			{/if}
			<button class="ibtn burger" type="button" aria-label={menu ? 'Close menu' : 'Open menu'} aria-expanded={menu} onclick={() => (menu = !menu)}>
				{#if menu}<X size={18} aria-hidden="true" />{:else}<List size={18} aria-hidden="true" />{/if}
			</button>
		</div>
	</div>
</header>

<style>
	.hs {
		max-width: 380px;
		height: 44px;
		min-width: 230px;
	}
	.hs input {
		min-width: 70px;
	}
	.hs .cat select {
		border: 0;
		background: transparent;
		font-weight: 500;
		max-width: 84px;
		outline: 0;
	}
	.hs input {
		font: inherit;
	}
	.curm {
		position: absolute;
		right: 0;
		top: 100%;
		padding-top: 8px;
		z-index: 70;
		visibility: hidden;
		opacity: 0;
		transform: translateY(6px);
		transition: opacity 180ms, transform 180ms, visibility 0s 180ms;
	}
	.cur:hover .curm,
	.cur:focus-within .curm {
		visibility: visible;
		opacity: 1;
		transform: none;
		transition-delay: 0s;
	}
	.curi {
		display: flex;
		width: 100%;
		border: 0;
		background: transparent;
		text-align: left;
		cursor: pointer;
	}
	.burger {
		display: none;
	}
	@media (max-width: 1100px) {
		.hs .cat {
			display: none;
		}
	}
	@media (max-width: 960px) {
		.hs {
			display: none;
		}
		.burger {
			display: inline-flex;
		}
		.mnav {
			display: none;
		}
		.mnav.open {
			display: flex;
			flex-direction: column;
			align-items: stretch;
			position: absolute;
			left: 0;
			right: 0;
			top: 100%;
			background: #fff;
			border-bottom: 1px solid var(--line);
			padding: 8px 16px 16px;
			z-index: 60;
		}
		.mnav.open :global(.dd .menu) {
			display: none;
		}
	}
	@media (max-width: 640px) {
		.hide-sm {
			display: none;
		}
	}
	/* Phones: the currency code, the chat icon and wide buttons make the row wider than the screen. */
	@media (max-width: 480px) {
		.hact {
			gap: 4px;
		}
		.curcode,
		.hact .curb :global(svg:last-child) {
			display: none;
		}
		.hact .btn {
			padding-inline: 12px;
		}
		.hact .hb:first-of-type {
			display: none;
		}
	}
</style>
