<script lang="ts">
	import { page } from '$app/state';
	import { enhance } from '$app/forms';
	import Meta from '$lib/ui/market/Meta.svelte';
	import Button from '$lib/ui/Button.svelte';

	let { data, children } = $props();
	const tabs = $derived([
		['profile', 'Profile'], ['company', 'Company'], ['notifications', 'Notifications'], ['security', 'Security'], ['team', 'Team'], ['plan', 'Plan'],
		...(data.me.company && data.me.company.kind !== 'importer' && ['owner', 'admin'].includes(data.me.role ?? '') ? [['payments', 'Payments']] : [])
	]);
	const here = $derived(page.url.pathname.split('/')[2] ?? 'profile');
	let strip: HTMLElement | undefined = $state();
	$effect(() => {
		// On a phone the strip scrolls; keep the open tab in view.
		void here;
		strip?.querySelector('[aria-current=page]')?.scrollIntoView({ inline: 'center', block: 'nearest' });
	});
</script>

<Meta title="Account" description="Your profile, company, notifications, security and team." noindex />

<div class="rq-page"><div class="wrap">
	<div class="rq-head">
		<div><h1>Account</h1><p>{data.me.profile.full_name}{data.me.company ? ` · ${data.me.company.legal_name}` : ''}{data.me.role ? ` · ${data.me.role}` : ''}</p>{#if data.mfa}<a class="mfa-b {data.mfa.enabled ? 'on' : 'off'}" href="/account/security">Two-step {data.mfa.enabled ? 'on' : data.mfa.policy === 'required' ? 'needed' : 'off'}</a>{/if}</div>
		<div class="row g8">
			{#if data.me.company && data.me.company.kind !== 'importer'}<a class="btn btn-o" href="/sell">Seller area</a>{/if}
			<form method="POST" action="/account/profile?/logout" use:enhance><Button type="submit" variant="outline">Sign out</Button></form>
		</div>
	</div>
	<nav class="tabs ac-tabs" aria-label="Account" bind:this={strip}>
		{#each tabs as [id, label] (id)}<a href="/account/{id}" class:on={here === id} aria-current={here === id ? 'page' : undefined}>{label}</a>{/each}
	</nav>
	<div class="ac-body">{@render children()}</div>
</div></div>

<style>
	.mfa-b { display: inline-block; margin-top: 6px; font-size: 12px; font-weight: 600; padding: 3px 10px; border-radius: 999px; text-decoration: none; }
	.mfa-b.on { background: #e6f6ec; color: #17653a; }
	.mfa-b.off { background: #fff4dc; color: #8a5a00; }
</style>
