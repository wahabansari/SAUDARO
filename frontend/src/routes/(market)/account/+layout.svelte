<script lang="ts">
	import { navigating } from '$app/state';
	import { page } from '$app/state';
	import { enhance } from '$app/forms';
	import Meta from '$lib/ui/market/Meta.svelte';
	import Button from '$lib/ui/Button.svelte';

	let { data, children } = $props();
	const tabs = $derived([
		['profile', 'Profile'], ['company', 'Company'], ['security', 'Security'], ['team', 'Team'], ['plan', 'Plan'],
		...(data.me.company && data.me.company.kind !== 'importer' && ['owner', 'admin'].includes(data.me.role ?? '') ? [['payments', 'Payments']] : [])
	]);
	const here = $derived(page.url.pathname.split('/')[2] ?? 'profile');
	const INTRO: Record<string, [string, string]> = {
		profile: ['Profile', 'Your name, photo and contact details.'],
		company: ['Company', 'Legal details, address and tax information shown on your deals.'],
		security: ['Security', 'Password, two-step sign-in, recovery codes and active sessions.'],
		team: ['Team', 'Invite colleagues and decide who can do what.'],
		plan: ['Plan', 'Your current plan, limits and upgrade requests.'],
		payments: ['Payments', 'How buyers pay you and where your payment details live.']
	};
	const intro = $derived(INTRO[here] ?? INTRO.profile);
	let strip: HTMLElement | undefined = $state();
	const switching = $derived(Boolean(navigating.to?.url.pathname.startsWith('/account/')));
	$effect(() => {
		// On a phone the strip scrolls; keep the open tab in view.
		void here;
		strip?.querySelector('[aria-current=page]')?.scrollIntoView({ inline: 'center', block: 'nearest' });
	});
</script>

<Meta title="Account" description="Your profile, company, security and team." noindex />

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
	<header class="ac-ph"><h2>{intro[0]}</h2><p>{intro[1]}</p></header>
	<div class="ac-layout">
		<div class="ac-body">
			{#if switching}
				<div class="card ac-card ac-sk" aria-busy="true" aria-label="Loading"><i class="h"></i><i class="l w60"></i><i class="l"></i><i class="l w80"></i><i class="l w40"></i><i class="b"></i></div>
			{:else}{@render children()}{/if}
		</div>
		<aside class="ac-rail" aria-label="Account overview">
			<section class="card ac-side">
				<h3>Your account</h3>
				<dl>
					<div><dt>Name</dt><dd>{data.me.profile.full_name}</dd></div>
					{#if data.me.company}<div><dt>Company</dt><dd>{data.me.company.legal_name}</dd></div>{/if}
					{#if data.me.role}<div><dt>Role</dt><dd class="cap">{data.me.role}</dd></div>{/if}
					{#if data.mfa}<div><dt>Two-step verification</dt><dd><a class="mfa-b {data.mfa.enabled ? 'on' : 'off'}" href="/account/security">{data.mfa.enabled ? 'On' : 'Off'}</a></dd></div>{/if}
				</dl>
			</section>
			<section class="card ac-side">
				<h3>Need help?</h3>
				<p class="muted sm">Guides for your account, verification and payments.</p>
				<div class="col g8" style="margin-top:10px"><a class="btn btn-o btn-sm" href="/help">Help centre</a><a class="btn btn-o btn-sm" href="/contact">Contact us</a></div>
			</section>
		</aside>
	</div>
</div></div>

<style>
	.ac-sk { padding: 22px; gap: 14px; }
	.ac-sk i { display: block; border-radius: 8px; background: linear-gradient(90deg, #f0f3f8 25%, #fff 50%, #f0f3f8 75%); background-size: 200% 100%; animation: ac-shim 1.2s linear infinite; }
	.ac-sk .h { height: 22px; width: 35%; } .ac-sk .l { height: 38px; } .ac-sk .b { height: 38px; width: 120px; border-radius: 999px; margin-left: auto; }
	.w60 { width: 60%; } .w80 { width: 80%; } .w40 { width: 40%; }
	@keyframes ac-shim { to { background-position: -200% 0; } }
	.mfa-b { margin-top: 0; }
	.mfa-b { display: inline-block; margin-top: 6px; font-size: 12px; font-weight: 600; padding: 3px 10px; border-radius: 999px; text-decoration: none; }
	.mfa-b.on { background: #e6f6ec; color: #17653a; }
	.mfa-b.off { background: #fff4dc; color: #8a5a00; }
</style>
