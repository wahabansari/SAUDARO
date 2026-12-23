<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import type { Component } from 'svelte';
	import CaretDown from 'phosphor-svelte/lib/CaretDown';
	import Spotlight from './Spotlight.svelte';
	import HoverMenu from '$lib/ui/HoverMenu.svelte';
	import { NavigationMenu } from 'bits-ui';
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
	import { compare, currency, gate } from '$lib/market/state.svelte';
	import type { CategoryNode } from '$lib/market/types';

	type Icon = Component<{ size?: number; weight?: 'duotone'; 'aria-hidden'?: 'true' }>;
	type Item = { href: string; icon: Icon; title: string; text: string; rfq?: boolean };

	let { signedIn, categories }: { signedIn: boolean; categories: CategoryNode[] } = $props();
	const CURRENCIES: Array<[string, string]> = [
		['USD', 'US dollar'], ['EUR', 'Euro'], ['GBP', 'British pound'], ['AED', 'UAE dirham'],
		['PKR', 'Pakistani rupee'], ['INR', 'Indian rupee'], ['CNY', 'Chinese yuan'], ['JPY', 'Japanese yen']
	];
	function openCompare(e: MouseEvent) {
		e.preventDefault();
		compare.open = true;
	}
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

	const WIDTHS = { market: 760, work: 560, help: 780 } as const;
	let navValue = $state('');
	let navEl = $state<HTMLElement | null>(null);
	let vx = $state(0);
	const closeNav = () => (navValue = '');
	// One panel opens from the left edge of the first trigger and stays put; switching menus only resizes it and slides the content.
	$effect(() => {
		if (!navEl || !navValue) return;
		const first = navEl.querySelector<HTMLElement>('[data-k]');
		if (!first) return;
		const root = navEl.getBoundingClientRect();
		const widest = Math.max(...Object.values(WIDTHS));
		const rowLeft = navEl.parentElement?.getBoundingClientRect().left ?? 12;
		const want = first.getBoundingClientRect().left - root.left;
		const max = window.innerWidth - root.left - widest - 12;
		vx = Math.max(Math.max(12, rowLeft) - root.left, Math.min(want, max));
	});
	let menu = $state(false);
	let spot = $state(false);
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
		// Ctrl/Cmd+K, or / when nobody is typing, opens the spotlight from any page.
		const onKey = (e: KeyboardEvent) => {
			const el = e.target as HTMLElement | null;
			const typing = !!el && (el.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName));
			if ((e.key.toLowerCase() === 'k' && (e.ctrlKey || e.metaKey)) || (e.key === '/' && !typing && !e.ctrlKey && !e.metaKey)) {
				e.preventDefault();
				spot = true;
			}
		};
		window.addEventListener('keydown', onKey);
		return () => window.removeEventListener('keydown', onKey);
	});
	$effect(() => {
		void path;
		menu = false;
	});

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

{#snippet item(i: Item, onclick?: (e: MouseEvent) => void)}
	<a href={i.href} class="mi" {onclick}><span class="mic"><i.icon size={20} aria-hidden="true" /></span><span><b>{i.title}</b><small>{i.text}</small></span></a>
{/snippet}

<div class="hx-top">
	<div class="wrap hx-topin">
		<nav class="hx-tnav" aria-label="Quick links">
			<a class="hx-tl" href="/stores" class:on={at('/stores', '/s/')}>Stores</a>
			<a class="hx-tl" href="/board" class:on={at('/board')}>RFQ board</a>
			<a class="hx-tl" href="/how-it-works" class:on={at('/how-it-works')}>How it works</a>
		</nav>
		<div class="hx-tright">
		<HoverMenu align="end" width="300px" offset={4}>
			{#snippet trigger({ open, props })}
				<button {...props} class="hx-tl" type="button" aria-label="Currency, {currency.code}"><Globe size={15} weight="duotone" aria-hidden="true" /><span class="hx-ts">{currency.code}</span><CaretDown class="hx-chv" size={12} aria-hidden="true" /></button>
			{/snippet}
			{#snippet panel({ close })}
				<div class="hm-h">Show prices in</div>
				<div class="hm-list hm-scroll">
					{#each CURRENCIES as [code, name] (code)}
						<button type="button" class="hm-i cur" class:on={currency.code === code} onclick={(e) => { pick(e, code); close(); }}><b>{code}</b><span>{name}</span></button>
					{/each}
				</div>
				<div class="hm-f">Rates are indicative. Deals, invoices and payments always use the currency agreed in the deal.{#if !signedIn} <a href="/login?next={encodeURIComponent(path)}">Sign in to save a default</a>.{/if}</div>
			{/snippet}
		</HoverMenu>
		<HoverMenu align="end" width="300px" offset={4}>
			{#snippet trigger({ props })}
				<button {...props} class="hx-tl" type="button">Pricing<CaretDown class="hx-chv" size={12} aria-hidden="true" /></button>
			{/snippet}
			{#snippet panel()}
				<div class="hm-list">{#each PRICING as i (i.href)}<a href={i.href} class="hm-i"><b>{i.title}</b><span>{i.text}</span></a>{/each}</div>
			{/snippet}
		</HoverMenu>
		{#if signedIn}
			<a class="hx-tl" href="/account/profile"><SignIn size={15} weight="duotone" aria-hidden="true" />Account</a>
		{:else}
			<a class="hx-tl" href="/login?next={encodeURIComponent(path + page.url.search)}"><SignIn size={15} weight="duotone" aria-hidden="true" />Sign in</a>
		{/if}
		</div>
	</div>
</div>

<header class="head hxh" class:hx-stuck={stuck}>
	<div class="wrap hx-row">
		<Logo />
		<NavigationMenu.Root class="hx-nav" bind:value={navValue} delayDuration={80} skipDelayDuration={400} aria-label="Primary" bind:ref={navEl}>
			<NavigationMenu.List class="hx-nl">
				<NavigationMenu.Item value="market">
					<NavigationMenu.Trigger class="hx-n {at('/catalog', '/categories', '/compare') ? 'on' : ''}" data-k="market">Marketplace<CaretDown class="hx-chv" size={13} aria-hidden="true" /></NavigationMenu.Trigger>
					<NavigationMenu.Content class="hx-nc">
						<div class="mega hm-mega side" style="width:{WIDTHS.market}px">
							<div class="mcol">
								<div class="mh">Find</div>
								{#each FIND as i (i.href)}{@render item(i, i.href === '/compare' ? openCompare : undefined)}{/each}
							</div>
							<div class="mcol">
								<div class="mh">Buy</div>
								{#each BUY as i (i.href)}{@render item(i, i.rfq ? rfq : undefined)}{/each}
							</div>
							<div class="mfeat">
								<div class="chips hx-chips">{#each categories.slice(0, 6) as c (c.slug)}<a href="/catalog/{c.slug}" onclick={closeNav}>{c.name}</a>{/each}</div>
								<div class="row g8 sm" style="color:var(--ink2)"><SealCheck size={16} weight="duotone" aria-hidden="true" />Every store is document-checked</div>
							</div>
						</div>
					</NavigationMenu.Content>
				</NavigationMenu.Item>
				{#if signedIn}
					<NavigationMenu.Item value="work">
						<NavigationMenu.Trigger class="hx-n {at('/rfqs', '/negotiations', '/orders', '/invoices', '/seller', '/samples', '/disputes') ? 'on' : ''}" data-k="work">Workspace{#if live.unread.rfqs_awaiting}<span class="dot-n" aria-label="{live.unread.rfqs_awaiting} RFQs with quotations to review">{live.unread.rfqs_awaiting}</span>{/if}<CaretDown class="hx-chv" size={13} aria-hidden="true" /></NavigationMenu.Trigger>
						<NavigationMenu.Content class="hx-nc">
							<div class="mega hm-mega" style="width:{WIDTHS.work}px">
								<div class="mcol">{#each WORK.slice(0, 2) as i (i.href)}{@render item(i)}{/each}</div>
								<div class="mcol">{#each WORK.slice(2) as i (i.href)}{@render item(i)}{/each}</div>
							</div>
						</NavigationMenu.Content>
					</NavigationMenu.Item>
				{/if}
				<NavigationMenu.Item value="help">
					<NavigationMenu.Trigger class="hx-n {at('/help', '/guides', '/tools', '/faqs') ? 'on' : ''}" data-k="help">Resources<CaretDown class="hx-chv" size={13} aria-hidden="true" /></NavigationMenu.Trigger>
					<NavigationMenu.Content class="hx-nc">
						<div class="mega hm-mega" style="--cols:3;width:{WIDTHS.help}px">
							<div class="mcol"><div class="mh">Learn</div>{#each LEARN as i (i.href)}{@render item(i)}{/each}</div>
							<div class="mcol"><div class="mh">Guides</div>{#each GUIDES as i (i.href)}{@render item(i)}{/each}</div>
							<div class="mcol"><div class="mh">Free tools</div>{#each TOOLS as i (i.href)}{@render item(i)}{/each}</div>
							<div class="mfeat">
								<span class="sm muted">Need a hand? We reply within one business day.</span>
								<a class="btn btn-p btn-sm" href="/contact" style="align-self:flex-start" onclick={closeNav}><Headset size={16} weight="duotone" aria-hidden="true" />Contact support<Arrow /></a>
							</div>
						</div>
					</NavigationMenu.Content>
				</NavigationMenu.Item>
			</NavigationMenu.List>
			<div class="hx-vpw" style="--vx:{vx}px"><NavigationMenu.Viewport class="hx-vp" /></div>
		</NavigationMenu.Root>
		<div class="hact">
			<button class="ibtn" type="button" aria-label="Search (Ctrl K)" aria-haspopup="dialog" onclick={() => (spot = true)}><MagnifyingGlass size={18} aria-hidden="true" /></button>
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
	{#if menu}
		<div class="hx-mob">
			<h5>Marketplace</h5>
			{#each [...FIND, ...BUY] as i (i.href)}<a href={i.href} onclick={i.rfq ? rfq : undefined}><i.icon size={18} weight="duotone" aria-hidden="true" />{i.title}</a>{/each}
			{#if signedIn}<h5>Workspace</h5>{#each WORK as i (i.href)}<a href={i.href}><i.icon size={18} weight="duotone" aria-hidden="true" />{i.title}</a>{/each}{/if}
			<h5>Resources</h5>
			{#each [...LEARN, ...GUIDES, ...TOOLS] as i (i.href)}<a href={i.href}><i.icon size={18} weight="duotone" aria-hidden="true" />{i.title}</a>{/each}
			<a href="/stores"><Storefront size={18} weight="duotone" aria-hidden="true" />Stores</a>
			<a href="/board"><ClipboardText size={18} weight="duotone" aria-hidden="true" />RFQ board</a>
			<a href="/how-it-works"><Question size={18} weight="duotone" aria-hidden="true" />How it works</a>
			<a href="/pricing"><Tag size={18} weight="duotone" aria-hidden="true" />Pricing</a>
		</div>
	{/if}
</header>
<Spotlight bind:open={spot} {categories} />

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
