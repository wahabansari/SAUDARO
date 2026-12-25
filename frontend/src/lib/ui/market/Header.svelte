<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import type { Component } from 'svelte';
	import CaretDown from 'phosphor-svelte/lib/CaretDown';
	import Spotlight from './Spotlight.svelte';
	import AccountMenu from './AccountMenu.svelte';
	import HoverMenu from '$lib/ui/HoverMenu.svelte';
	import { NavigationMenu } from 'bits-ui';
	import MagnifyingGlass from 'phosphor-svelte/lib/MagnifyingGlass';
	import Storefront from 'phosphor-svelte/lib/Storefront';
	import SealCheck from 'phosphor-svelte/lib/SealCheck';
	import Scales from 'phosphor-svelte/lib/Scales';
	import Globe from 'phosphor-svelte/lib/Globe';
	import Compass from 'phosphor-svelte/lib/Compass';
	import FileText from 'phosphor-svelte/lib/FileText';
	import List from 'phosphor-svelte/lib/List';
	import X from 'phosphor-svelte/lib/X';
	import ChatCircle from 'phosphor-svelte/lib/ChatCircle';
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
	import Package from 'phosphor-svelte/lib/Package';
	import Tag from 'phosphor-svelte/lib/Tag';
	import { live } from '$lib/chat/live.svelte';
	import Logo from '$lib/ui/Logo.svelte';
	import Arrow from '$lib/ui/Arrow.svelte';
	import { compare, currency, gate } from '$lib/market/state.svelte';
	import type { CategoryNode } from '$lib/market/types';

	type Icon = Component<{ size?: number; weight?: 'duotone'; 'aria-hidden'?: 'true' }>;
	type Item = { href: string; icon: Icon; title: string; text: string; rfq?: boolean };

	let { signedIn, categories, who = null }: { signedIn: boolean; categories: CategoryNode[]; who?: { name: string; company: string | null; avatar: string | null } | null } = $props();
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
	const SELL: Item[] = [
		{ href: '/sell', icon: Storefront, title: 'Open a store', text: 'List products and get found by buyers' },
		{ href: '/samples', icon: Package, title: 'Sample requests', text: 'Send or ask for samples before an order' }
	];
	const LEARN: Item[] = [
		{ href: '/help', icon: Lifebuoy, title: 'Help centre', text: 'Guides and answers' },
		{ href: '/how-it-works', icon: Compass, title: 'How it works', text: 'From RFQ to delivery' },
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
		{ href: '/invoices', icon: Receipt, title: 'Invoices', text: 'Proforma and final' },
		{ href: '/samples', icon: Package, title: 'Samples', text: 'Sample requests sent and received' },
		{ href: '/disputes', icon: ShieldCheck, title: 'Problem reports', text: 'Open issues on your orders' },
		{ href: '/seller/rfqs', icon: ClipboardText, title: 'RFQs for my store', text: 'Requests that match your products' }
	];
	const PRICING: Item[] = [
		{ href: '/pricing', icon: Tag, title: 'Plans and pricing', text: 'Starter is free. Pro and Business add more listings and quotes' },
		{ href: '/trade-assurance', icon: ShieldCheck, title: 'Trade assurance', text: 'Protected payments, delivery record and disputes' },
		{ href: '/trust/verification', icon: SealCheck, title: 'Verification levels', text: 'What Saudaro checks before a store gets a badge' },
		{ href: '/safety-disputes', icon: Handshake, title: 'Disputes and refunds', text: 'How a problem report is reviewed and settled' },
		{ href: '/contact', icon: Headset, title: 'Talk to us', text: 'Questions about plans, billing or bank transfer' }
	];

	let navValue = $state('');
	let navEl = $state<HTMLElement | null>(null);
	const closeNav = () => (navValue = '');
	let offsets = $state<Record<string, number>>({});
	// Where each link sits is measured once (and on resize), so the panel opens already in place and does not jump.
	$effect(() => {
		if (!navEl) return;
		const root = (navEl.parentElement ?? navEl).getBoundingClientRect();
		const measure = () => {
			const r = (navEl!.parentElement ?? navEl!).getBoundingClientRect();
			const next: Record<string, number> = {};
			for (const t of navEl!.querySelectorAll<HTMLElement>('[data-k]')) next[t.dataset.k ?? ''] = t.getBoundingClientRect().left - r.left;
			offsets = next;
		};
		void root;
		measure();
		const ro = new ResizeObserver(measure);
		ro.observe(navEl);
		window.addEventListener('resize', measure);
		return () => {
			ro.disconnect();
			window.removeEventListener('resize', measure);
		};
	});
	const vx = $derived(Math.max(0, offsets[navValue] ?? 0));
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
	<a href={i.href} class="mi" {onclick}><span class="mic"><i.icon size={20} weight="duotone" aria-hidden="true" /></span><span><b>{i.title}</b><small>{i.text}</small></span></a>
{/snippet}

<header class="head hxh" class:hx-stuck={stuck}>
	<div class="wrap hx-row">
		<Logo />
		<NavigationMenu.Root class="hx-nav" bind:value={navValue} delayDuration={80} skipDelayDuration={400} aria-label="Primary" bind:ref={navEl}>
			<NavigationMenu.List class="hx-nl">
				<NavigationMenu.Item value="market">
					<NavigationMenu.Trigger class="hx-n {at('/catalog', '/categories', '/compare') ? 'on' : ''}" data-k="market">Marketplace<CaretDown class="hx-chv" size={13} aria-hidden="true" /></NavigationMenu.Trigger>
					<NavigationMenu.Content class="hx-nc">
						<div class="mega hm-mega vert"><div class="mcol"><div class="mh">Find</div>{#each FIND as i (i.href)}{@render item(i, i.href === '/compare' ? openCompare : undefined)}{/each}</div><div class="mcol"><div class="mh">Buy</div>{#each BUY as i (i.href)}{@render item(i, i.rfq ? rfq : undefined)}{/each}</div><div class="mcol"><div class="mh">Sell</div>{#each SELL as i (i.href)}{@render item(i)}{/each}</div></div>
					</NavigationMenu.Content>
				</NavigationMenu.Item>
				{#if signedIn}
					<NavigationMenu.Item value="work">
						<NavigationMenu.Trigger class="hx-n {at('/rfqs', '/negotiations', '/orders', '/invoices', '/seller', '/samples', '/disputes') ? 'on' : ''}" data-k="work">Workspace{#if live.unread.rfqs_awaiting}<span class="dot-n" aria-label="{live.unread.rfqs_awaiting} RFQs with quotations to review">{live.unread.rfqs_awaiting}</span>{/if}<CaretDown class="hx-chv" size={13} aria-hidden="true" /></NavigationMenu.Trigger>
						<NavigationMenu.Content class="hx-nc">
						<div class="mega hm-mega vert"><div class="mcol">{#each WORK as i (i.href)}{@render item(i)}{/each}</div></div>
					</NavigationMenu.Content>
					</NavigationMenu.Item>
				{/if}
				<NavigationMenu.Item value="pricing">
					<NavigationMenu.Trigger class="hx-n {at('/pricing', '/trade-assurance', '/trust') ? 'on' : ''}" data-k="pricing">Pricing<CaretDown class="hx-chv" size={13} aria-hidden="true" /></NavigationMenu.Trigger>
					<NavigationMenu.Content class="hx-nc">
						<div class="mega hm-mega vert wide"><div class="mcol">{#each PRICING as i (i.href)}{@render item(i)}{/each}</div></div>
					</NavigationMenu.Content>
				</NavigationMenu.Item>
				<NavigationMenu.Item value="help">
					<NavigationMenu.Trigger class="hx-n {at('/help', '/guides', '/tools', '/faqs') ? 'on' : ''}" data-k="help">Resources<CaretDown class="hx-chv" size={13} aria-hidden="true" /></NavigationMenu.Trigger>
					<NavigationMenu.Content class="hx-nc">
						<div class="mega hm-mega vert"><div class="mcol"><div class="mh">Learn</div>{#each LEARN.slice(0, 3) as i (i.href)}{@render item(i)}{/each}</div><div class="mcol"><div class="mh">Guides</div>{#each GUIDES as i (i.href)}{@render item(i)}{/each}</div><div class="mcol"><div class="mh">Tools</div>{#each TOOLS as i (i.href)}{@render item(i)}{/each}</div></div>
					</NavigationMenu.Content>
				</NavigationMenu.Item>
			</NavigationMenu.List>
			<div class="hx-vpw" style="--vx:{vx}px"><NavigationMenu.Viewport class="hx-vp" /></div>
		</NavigationMenu.Root>
		<div class="hact">
			<HoverMenu align="end" width="224px" offset={22}>
				{#snippet trigger({ open, props })}
					<button {...props} class="hx-tl" type="button" aria-label="Currency, {currency.code}"><span class="hx-ts">{currency.code}</span><CaretDown class="hx-chv" size={12} aria-hidden="true" /></button>
				{/snippet}
				{#snippet panel({ close })}
					<div class="hm-list hm-scroll">
						{#each CURRENCIES as [code, name] (code)}
							<button type="button" class="hm-i cur" class:on={currency.code === code} onclick={(e) => { pick(e, code); close(); }}><b>{code}</b><span>{name}</span></button>
						{/each}
					</div>
				{/snippet}
			</HoverMenu>
			<button class="ibtn" type="button" aria-label="Search (Ctrl K)" aria-haspopup="dialog" onclick={() => (spot = true)}><MagnifyingGlass size={18} aria-hidden="true" weight="duotone" /></button>
			{#if signedIn}
				<a class="btn btn-o hide-sm" href="/rfqs/new" onclick={rfq}><FileText size={16} weight="duotone" aria-hidden="true" />Post RFQ</a>
				<a class="ibtn hb" href="/chats" aria-label="Chats{live.unread.threads ? `, ${live.unread.threads} unread` : ''}"><ChatCircle size={18} aria-hidden="true" weight="duotone" />{#if live.unread.threads}<span class="dot-n">{live.unread.threads > 99 ? '99+' : live.unread.threads}</span>{/if}</a>
				<AccountMenu {who} />
			{:else}
				<a class="btn btn-p" href="/login?next={encodeURIComponent(path + page.url.search)}">Log in / Sign up<Arrow /></a>
			{/if}
			<button class="ibtn hx-burger" type="button" aria-label={menu ? 'Close menu' : 'Open menu'} aria-expanded={menu} onclick={() => (menu = !menu)}>
				{#if menu}<X size={18} aria-hidden="true" weight="duotone" />{:else}<List size={18} aria-hidden="true" weight="duotone" />{/if}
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
