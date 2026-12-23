<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import type { Component } from 'svelte';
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
	import ClipboardText from 'phosphor-svelte/lib/ClipboardText';
	import Truck from 'phosphor-svelte/lib/Truck';
	import Lifebuoy from 'phosphor-svelte/lib/Lifebuoy';
	import Question from 'phosphor-svelte/lib/Question';
	import BookOpen from 'phosphor-svelte/lib/BookOpen';
	import Boat from 'phosphor-svelte/lib/Boat';
	import Files from 'phosphor-svelte/lib/Files';
	import Calculator from 'phosphor-svelte/lib/Calculator';
	import Receipt from 'phosphor-svelte/lib/Receipt';
	import Headset from 'phosphor-svelte/lib/Headset';
	import ShieldCheck from 'phosphor-svelte/lib/ShieldCheck';
	import SignIn from 'phosphor-svelte/lib/SignIn';
	import Handshake from 'phosphor-svelte/lib/Handshake';
	import Tag from 'phosphor-svelte/lib/Tag';
	import { live } from '$lib/chat/live.svelte';
	import Logo from '$lib/ui/Logo.svelte';
	import Arrow from '$lib/ui/Arrow.svelte';
	import { currency, gate } from '$lib/market/state.svelte';
	import type { CategoryNode } from '$lib/market/types';

	type Icon = Component<{ size?: number; weight?: 'duotone'; 'aria-hidden'?: 'true' }>;
	type Item = { href: string; icon: Icon; title: string; text: string; rfq?: boolean };

	let { signedIn, categories }: { signedIn: boolean; categories: CategoryNode[] } = $props();
	const CURRENCIES: Array<[string, string]> = [
		['USD', 'US dollar'], ['EUR', 'Euro'], ['GBP', 'British pound'], ['AED', 'UAE dirham'],
		['PKR', 'Pakistani rupee'], ['INR', 'Indian rupee'], ['CNY', 'Chinese yuan'], ['JPY', 'Japanese yen']
	];
	const FIND: Item[] = [
		{ href: '/catalog', icon: Storefront, title: 'Browse listings', text: 'Products from verified stores' },
		{ href: '/stores', icon: SealCheck, title: 'Verified stores', text: 'Documents and shipping record' },
		{ href: '/compare', icon: Scales, title: 'Compare suppliers', text: 'Side-by-side quotations' }
	];
	const BUY: Item[] = [
		{ href: '/rfqs/new', icon: FileText, title: 'Post an RFQ', text: 'Let exporters quote for you', rfq: true },
		{ href: '/board', icon: ClipboardText, title: 'RFQ board', text: 'Open requests from buyers' },
		{ href: '/orders', icon: Truck, title: 'Track an order', text: 'Milestones and documents' }
	];
	const LEARN: Item[] = [
		{ href: '/help', icon: Lifebuoy, title: 'Help centre', text: 'Guides and answers' },
		{ href: '/faqs', icon: Question, title: 'FAQs', text: 'Quick answers' },
		{ href: '/guides/glossary', icon: BookOpen, title: 'Trade glossary', text: 'Terms in plain words' }
	];
	const GUIDES: Item[] = [
		{ href: '/guides/incoterms', icon: Globe, title: 'Incoterms 2020', text: 'Who pays for what' },
		{ href: '/guides/shipping-customs', icon: Boat, title: 'Shipping and customs', text: 'Modes, costs, steps' },
		{ href: '/guides/customs-documents', icon: Files, title: 'Customs documents', text: 'What to prepare' }
	];
	const TOOLS: Item[] = [
		{ href: '/tools/landed-cost', icon: Calculator, title: 'Landed cost', text: 'Real price, delivered' },
		{ href: '/tools/hs-code-finder', icon: MagnifyingGlass, title: 'HS code finder', text: 'Find your customs code' },
		{ href: '/invoices/new', icon: Receipt, title: 'Invoice generator', text: 'Branded proforma' }
	];
	const WORK: Item[] = [
		{ href: '/rfqs', icon: FileText, title: 'My RFQs', text: 'Requests and quotations' },
		{ href: '/negotiations', icon: Handshake, title: 'Negotiations', text: 'Offers and counter-offers' },
		{ href: '/orders', icon: Truck, title: 'Orders', text: 'Payments, shipping, documents' },
		{ href: '/invoices', icon: Receipt, title: 'Invoices', text: 'Proforma and final' }
	];
	const PRICING: Item[] = [
		{ href: '/pricing', icon: Tag, title: 'Pricing and fees', text: 'Free for importers, simple fees for sellers' },
		{ href: '/trade-assurance', icon: ShieldCheck, title: 'Trade assurance', text: 'Protected payments and disputes' },
		{ href: '/trust/verification', icon: SealCheck, title: 'Verification levels', text: 'What Saudaro checks for every store' }
	];

	let q = $state(page.url.searchParams.get('q') ?? '');
	let cat = $state('');
	let menu = $state(false);
	let searching = $state(false);
	let stuck = $state(false);
	const path = $derived(page.url.pathname);
	const at = (...prefixes: string[]) => prefixes.some((p) => path.startsWith(p));

	$effect(() => {
		const onScroll = () => (stuck = window.scrollY > 4);
		onScroll();
		window.addEventListener('scroll', onScroll, { passive: true });
		return () => window.removeEventListener('scroll', onScroll);
	});
	$effect(() => {
		void path;
		menu = false;
		searching = false;
	});

	function search(e: SubmitEvent) {
		e.preventDefault();
		const p = new URLSearchParams();
		if (q.trim().length >= 2) p.set('q', q.trim());
		void goto(`${cat ? `/catalog/${cat}` : '/catalog'}${p.size ? `?${p}` : ''}`);
		menu = false;
		searching = false;
	}
	function rfq(e: MouseEvent) {
		if (!signedIn) {
			e.preventDefault();
			gate.show('to post an RFQ');
		}
	}
	function pick(e: MouseEvent, code: string) {
		currency.set(code, signedIn);
		(e.currentTarget as HTMLElement).blur();
	}
</script>

<div class="hx-top">
	<div class="wrap hx-topin">
		<div class="hx-dd hx-cur">
			<button class="hx-tl" type="button" aria-haspopup="true"><Globe size={15} weight="duotone" aria-hidden="true" /><span class="hx-ts">{currency.code}</span><CaretDown class="hx-chv" size={12} aria-hidden="true" /></button>
			<div class="hx-pop">
				<div class="hx-panel">
					<div class="cuh">Show prices in</div>
					{#each CURRENCIES as [code, name] (code)}
						<button type="button" class="curi" class:on={currency.code === code} onclick={(e) => pick(e, code)}><b>{code}</b><span>{name}</span></button>
					{/each}
					<div class="cuf">Rates are indicative. Deals, invoices and payments always use the currency agreed in the deal.{#if !signedIn} <a href="/login?next={encodeURIComponent(path)}" style="display:inline;padding:0">Sign in to save a default</a>.{/if}</div>
				</div>
			</div>
		</div>
		<div class="hx-dd">
			<button class="hx-tl" type="button" aria-haspopup="true">Pricing<CaretDown class="hx-chv" size={12} aria-hidden="true" /></button>
			<div class="hx-pop">
				<div class="hx-panel">{#each PRICING as i (i.href)}<a href={i.href}><b>{i.title}</b><span>{i.text}</span></a>{/each}</div>
			</div>
		</div>
		{#if signedIn}
			<a class="hx-tl" href="/account/profile"><SignIn size={15} weight="duotone" aria-hidden="true" />Account</a>
		{:else}
			<a class="hx-tl" href="/login?next={encodeURIComponent(path + page.url.search)}"><SignIn size={15} weight="duotone" aria-hidden="true" />Sign in</a>
		{/if}
	</div>
</div>

<header class="head hxh" class:hx-stuck={stuck}>
	<div class="wrap">
		<Logo />
		<nav class="hx-nav" aria-label="Primary">
			<div class="hx-item">
				<a href="/catalog" class="hx-n" class:on={at('/catalog', '/categories', '/compare')}>Marketplace<CaretDown class="hx-chv" size={13} aria-hidden="true" /></a>
				<div class="hx-sec">
					<div class="mega" style="--w:820px;grid-template-columns:1fr 1fr 260px">
						<div class="mcol">
							<div class="mh">Find</div>
							{#each FIND as i (i.href)}<a href={i.href} class="mi"><span class="mic"><i.icon size={20} weight="duotone" aria-hidden="true" /></span><span><b>{i.title}</b><small>{i.text}</small></span></a>{/each}
						</div>
						<div class="mcol">
							<div class="mh">Buy</div>
							{#each BUY as i (i.href)}<a href={i.href} class="mi" onclick={i.rfq ? rfq : undefined}><span class="mic"><i.icon size={20} weight="duotone" aria-hidden="true" /></span><span><b>{i.title}</b><small>{i.text}</small></span></a>{/each}
						</div>
						<div class="mfeat">
							<b style="font-size:15px">Popular categories</b>
							<div class="chips hx-chips">{#each categories.slice(0, 6) as c (c.slug)}<a href="/catalog/{c.slug}">{c.name}</a>{/each}</div>
							<div class="row g8 sm" style="margin-top:auto;color:var(--ink2)"><SealCheck size={16} weight="duotone" aria-hidden="true" />Every store is document-checked</div>
						</div>
					</div>
				</div>
			</div>
			<a class="hx-n" href="/stores" class:on={at('/stores', '/s/')}>Stores</a>
			<a class="hx-n" href="/board" class:on={at('/board')}>RFQ board</a>
			<a class="hx-n" href="/how-it-works" class:on={at('/how-it-works')}>How it works</a>
			{#if signedIn}
				<div class="hx-item">
					<a href="/rfqs" class="hx-n" class:on={at('/rfqs', '/negotiations', '/orders', '/invoices', '/seller', '/samples', '/disputes')}>Workspace{#if live.unread.rfqs_awaiting}<span class="dot-n" aria-label="{live.unread.rfqs_awaiting} RFQs with quotations to review">{live.unread.rfqs_awaiting}</span>{/if}<CaretDown class="hx-chv" size={13} aria-hidden="true" /></a>
					<div class="hx-sec">
						<div class="mega" style="--w:560px;grid-template-columns:1fr 1fr">
							<div class="mcol">{#each WORK.slice(0, 2) as i (i.href)}<a href={i.href} class="mi"><span class="mic"><i.icon size={20} weight="duotone" aria-hidden="true" /></span><span><b>{i.title}</b><small>{i.text}</small></span></a>{/each}</div>
							<div class="mcol">{#each WORK.slice(2) as i (i.href)}<a href={i.href} class="mi"><span class="mic"><i.icon size={20} weight="duotone" aria-hidden="true" /></span><span><b>{i.title}</b><small>{i.text}</small></span></a>{/each}</div>
						</div>
					</div>
				</div>
			{/if}
			<div class="hx-item">
				<a href="/help" class="hx-n" class:on={at('/help', '/guides', '/tools', '/faqs')}>Resources<CaretDown class="hx-chv" size={13} aria-hidden="true" /></a>
				<div class="hx-sec">
					<div class="mega" style="--w:900px;grid-template-columns:1fr 1fr 1fr 240px">
						<div class="mcol"><div class="mh">Learn</div>{#each LEARN as i (i.href)}<a href={i.href} class="mi"><span class="mic"><i.icon size={20} weight="duotone" aria-hidden="true" /></span><span><b>{i.title}</b><small>{i.text}</small></span></a>{/each}</div>
						<div class="mcol"><div class="mh">Guides</div>{#each GUIDES as i (i.href)}<a href={i.href} class="mi"><span class="mic"><i.icon size={20} weight="duotone" aria-hidden="true" /></span><span><b>{i.title}</b><small>{i.text}</small></span></a>{/each}</div>
						<div class="mcol"><div class="mh">Free tools</div>{#each TOOLS as i (i.href)}<a href={i.href} class="mi"><span class="mic"><i.icon size={20} weight="duotone" aria-hidden="true" /></span><span><b>{i.title}</b><small>{i.text}</small></span></a>{/each}</div>
						<div class="mfeat">
							<b style="font-size:15px">Need a hand?</b>
							<p class="sm muted">Our team replies within one business day.</p>
							<a class="btn btn-p btn-sm" href="/contact" style="align-self:flex-start"><Headset size={16} weight="duotone" aria-hidden="true" />Contact support<Arrow /></a>
						</div>
					</div>
				</div>
			</div>
		</nav>
		<div class="hact">
			<button class="ibtn" type="button" aria-label="Search products" aria-expanded={searching} onclick={() => (searching = !searching)}><MagnifyingGlass size={18} aria-hidden="true" /></button>
			<a class="btn btn-o hide-sm" href="/rfqs/new" onclick={rfq}><FileText size={16} weight="duotone" aria-hidden="true" />Post RFQ</a>
			{#if signedIn}
				<a class="ibtn hb" href="/chats" aria-label="Chats{live.unread.threads ? `, ${live.unread.threads} unread` : ''}"><ChatCircle size={18} aria-hidden="true" />{#if live.unread.threads}<span class="dot-n">{live.unread.threads > 99 ? '99+' : live.unread.threads}</span>{/if}</a>
				<a class="ibtn hb" href="/notifications" aria-label="Notifications{live.unread.notifications ? `, ${live.unread.notifications} unread` : ''}"><Bell size={18} aria-hidden="true" />{#if live.unread.notifications}<span class="dot-n">{live.unread.notifications > 99 ? '99+' : live.unread.notifications}</span>{/if}</a>
				<a class="btn btn-t hide-sm" href="/sell">Sell</a>
				<a class="btn btn-p" href="/account/profile">Account</a>
			{:else}
				<a class="btn btn-p" href="/signup">Join free<Arrow /></a>
			{/if}
			<button class="ibtn hx-burger" type="button" aria-label={menu ? 'Close menu' : 'Open menu'} aria-expanded={menu} onclick={() => (menu = !menu)}>
				{#if menu}<X size={18} aria-hidden="true" />{:else}<List size={18} aria-hidden="true" />{/if}
			</button>
		</div>
	</div>
	{#if searching}
		<div class="hx-search">
			<div class="wrap">
				<form class="search" role="search" onsubmit={search}>
					<label class="cat">
						<span class="sr-only">Category</span>
						<select bind:value={cat} aria-label="Category">
							<option value="">All</option>
							{#each categories as c (c.slug)}<option value={c.slug}>{c.name}</option>{/each}
						</select>
					</label>
					<!-- svelte-ignore a11y_autofocus -->
					<input type="search" bind:value={q} placeholder="Search products" aria-label="Search products" maxlength="80" autofocus />
					<button class="go" type="submit" aria-label="Search"><MagnifyingGlass size={18} weight="bold" aria-hidden="true" /></button>
				</form>
			</div>
		</div>
	{/if}
	{#if menu}
		<div class="hx-mob">
			<h5>Marketplace</h5>
			{#each [...FIND, ...BUY] as i (i.href)}<a href={i.href} onclick={i.rfq ? rfq : undefined}><i.icon size={18} weight="duotone" aria-hidden="true" />{i.title}</a>{/each}
			{#if signedIn}<h5>Workspace</h5>{#each WORK as i (i.href)}<a href={i.href}><i.icon size={18} weight="duotone" aria-hidden="true" />{i.title}</a>{/each}{/if}
			<h5>Resources</h5>
			{#each [...LEARN, ...GUIDES, ...TOOLS] as i (i.href)}<a href={i.href}><i.icon size={18} weight="duotone" aria-hidden="true" />{i.title}</a>{/each}
			<a href="/how-it-works"><Question size={18} weight="duotone" aria-hidden="true" />How it works</a>
			<a href="/pricing"><Tag size={18} weight="duotone" aria-hidden="true" />Pricing</a>
		</div>
	{/if}
</header>

<style>
	.hide-sm {
		display: inline-flex;
	}
	@media (max-width: 640px) {
		.hide-sm {
			display: none;
		}
	}
	.hact :global(.hb) {
		position: relative;
	}
	/* Phones: keep the actions inside the screen. */
	@media (max-width: 480px) {
		.hact {
			gap: 4px;
		}
		.hact :global(.btn) {
			padding-inline: 12px;
		}
		.hact :global(.hb:first-of-type) {
			display: none;
		}
	}
</style>
