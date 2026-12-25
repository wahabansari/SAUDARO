<script lang="ts">
	import { DropdownMenu } from 'bits-ui';
	import { goto } from '$app/navigation';
	import UserCircle from 'phosphor-svelte/lib/UserCircle';
	import User from 'phosphor-svelte/lib/User';
	import Buildings from 'phosphor-svelte/lib/Buildings';
	import ShieldCheck from 'phosphor-svelte/lib/ShieldCheck';
	import UsersThree from 'phosphor-svelte/lib/UsersThree';
	import CreditCard from 'phosphor-svelte/lib/CreditCard';
	import SignOut from 'phosphor-svelte/lib/SignOut';
	import Storefront from 'phosphor-svelte/lib/Storefront';
	import type { Component } from 'svelte';

	let { who = null }: { who?: { name: string; company: string | null; avatar: string | null } | null } = $props();
	let signOutForm = $state<HTMLFormElement | undefined>();
	const initial = $derived((who?.name ?? '?').trim().slice(0, 1).toUpperCase());

	type Row = { href: string; label: string; icon: Component<any> };
	const ROWS: Row[] = [
		{ href: '/account/profile', label: 'Profile', icon: User },
		{ href: '/account/company', label: 'Company', icon: Buildings },
		{ href: '/account/security', label: 'Security', icon: ShieldCheck },
		{ href: '/account/team', label: 'Team', icon: UsersThree },
		{ href: '/account/payments', label: 'Payments', icon: CreditCard }
	];
</script>

<DropdownMenu.Root>
	<DropdownMenu.Trigger class="ibtn" aria-label="Account menu">{#if who?.avatar}<img class="am-tav" src={who.avatar} alt="" />{:else}<UserCircle size={22} weight="duotone" aria-hidden="true" />{/if}</DropdownMenu.Trigger>
	<DropdownMenu.Portal>
		<DropdownMenu.Content class="am" preventScroll={false} side="bottom" align="end" sideOffset={22} collisionPadding={12}>
			{#if who}
				<div class="am-who">
					<span class="am-av">{#if who.avatar}<img src={who.avatar} alt="" />{:else}{initial}{/if}</span>
					<span class="am-nm"><b>{who.name}</b>{#if who.company}<small>{who.company}</small>{/if}</span>
				</div>
			{/if}
			{#each ROWS as r (r.href)}
				<DropdownMenu.Item class="am-i" onSelect={() => goto(r.href)}>
					<r.icon size={18} weight="duotone" aria-hidden="true" />{r.label}
				</DropdownMenu.Item>
			{/each}
			<DropdownMenu.Separator class="am-sep" />
			<DropdownMenu.Item class="am-i" onSelect={() => goto('/sell')}><Storefront size={18} weight="duotone" aria-hidden="true" />Sell on Saudaro</DropdownMenu.Item>
			<DropdownMenu.Separator class="am-sep" />
			<DropdownMenu.Item class="am-i am-out" onSelect={() => signOutForm?.requestSubmit()}>
				<SignOut size={18} weight="duotone" aria-hidden="true" />Sign out
			</DropdownMenu.Item>
		</DropdownMenu.Content>
	</DropdownMenu.Portal>
</DropdownMenu.Root>
<!-- Outside the menu on purpose: the menu closes (and its content goes away) the moment Sign out is picked. -->
<form bind:this={signOutForm} method="POST" action="/account/profile?/logout" hidden></form>
