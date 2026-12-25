<script lang="ts">
	import { goto, invalidateAll } from '$app/navigation';
	import { page, navigating } from '$app/state';
	import { onMount } from 'svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	import { live } from '$lib/chat/live.svelte';
	import { relTime, tone, initials } from '$lib/chat/format';
	import MagnifyingGlass from 'phosphor-svelte/lib/MagnifyingGlass';
	let searching = $state(false);

	let { data, children } = $props();
	const c = $derived(data.threads.counts);
	const tabs = $derived([
		{ id: 'all', label: 'All', n: c.all },
		{ id: 'unread', label: 'Unread', n: c.unread },
		{ id: 'offers', label: 'Offers', n: c.offers },
		{ id: 'orders', label: 'Orders', n: c.orders }
	]);
	const open = $derived(Boolean(page.params.id));
	// Moving to another conversation: keep the list, show a spinner in the chat area until it is ready.
	const loading = $derived(Boolean(navigating.to?.params?.id) && navigating.to?.params?.id !== page.params.id);
	let text = $state('');
	$effect(() => {
		text = data.q;
	});
	let timer: ReturnType<typeof setTimeout>;
	function go(tab: string, q: string) {
		const p = new URLSearchParams();
		if (tab !== 'all') p.set('tab', tab);
		if (q.trim().length >= 2) p.set('q', q.trim());
		const base = page.params.id ? `/chats/${page.params.id}` : '/chats';
		void goto(`${base}${p.size ? `?${p}` : ''}`, { replaceState: true, keepFocus: true, noScroll: true });
	}
	const typed = () => {
		clearTimeout(timer);
		timer = setTimeout(() => go(data.tab, text), 300);
	};
	// New messages and offers move the list: look again, but not more than once a second.
	let last = 0;
	onMount(() =>
		live.on((e) => {
			if (!['message.new', 'offer.updated', 'thread.read', 'resync'].includes(e.name)) return;
			const now = Date.now();
			if (now - last < 1000) return;
			last = now;
			void invalidateAll();
		})
	);
</script>

<Meta title="Chats" description="Your conversations with stores and buyers." noindex />

<div class="ch-page"><div class="wrap">
	<div class="wa" class:open>
		<aside class="list" aria-label="Conversations">
			<div class="lhd">
				<h2>Chats</h2>
				<span class="row g4"><button type="button" class="ibtn" aria-label="Search chats" aria-pressed={searching} onclick={() => (searching = !searching)}><MagnifyingGlass size={20} aria-hidden="true" weight="duotone" /></button></span>
			</div>
			{#if searching || text}
				<div class="srow"><div class="inp"><MagnifyingGlass size={16} aria-hidden="true" weight="duotone" /><input type="search" placeholder="Search or start new chat" aria-label="Search chats" bind:value={text} oninput={typed} maxlength="80" /></div></div>
			{/if}
			<div class="ftabs" role="tablist" aria-label="Filter conversations">
				{#each tabs as t (t.id)}
					<button type="button" role="tab" aria-selected={data.tab === t.id} class:on={data.tab === t.id} onclick={() => go(t.id, text)}>{t.label}{#if t.n && t.id !== 'all'}<span class="n">{t.n}</span>{/if}</button>
				{/each}
			</div>
			<ul class="chats">
				{#each data.threads.items as t (t.id)}
					<li>
						<a class="thr" class:on={(navigating.to?.params?.id ?? page.params.id) === t.id} href="/chats/{t.id}" aria-current={page.params.id === t.id ? 'page' : undefined}>
							<span class="avatar round {tone(t.other.name)}" aria-hidden="true">{initials(t.other.name)}</span>
							<span class="grow">
								<span class="r1"><b>{t.other.name}</b><span class="xs" class:hot={t.unread}>{t.last_message ? relTime(t.last_message.at) : ''}</span></span>
								<span class="r2"><span class="pv">{t.last_message?.preview ?? t.subject ?? 'No messages yet'}</span>{#if t.unread}<span class="un" aria-label="{t.unread} unread">{t.unread}</span>{/if}</span>
							</span>
						</a>
					</li>
				{:else}
					<li class="none">{data.q || data.tab !== 'all' ? 'No conversations match.' : 'No conversations yet. Send a quotation or message a store to start one.'}</li>
				{/each}
			</ul>
		</aside>
		{#if loading}
			<section class="pane" aria-busy="true" aria-label="Loading conversation">
				<div class="phd"><span class="sk sk-c"></span><div class="who"><span class="sk sk-l w40"></span><span class="sk sk-l w20"></span></div></div>
				<div class="dealbar"><span class="sk sk-b"></span><div class="dp"><span class="sk sk-l w30"></span></div><span class="sk sk-l w15"></span><span class="sk sk-l w15"></span></div>
				<div class="msgs">
					<span class="sk sk-m a"></span><span class="sk sk-m b"></span><span class="sk sk-m c"></span><span class="sk sk-o a"></span><span class="sk sk-m b"></span>
				</div>
				<div class="compose"><div class="box"><span class="sk sk-l w30"></span></div><span class="sendb sk"></span></div>
				<aside class="drawer"><div class="dh"><b>Deal info</b></div><div class="dscroll"><div class="prof"><span class="sk sk-av"></span><span class="sk sk-l w40"></span></div><div class="dsec"><span class="sk sk-l w30"></span><span class="sk sk-l"></span><span class="sk sk-l"></span><span class="sk sk-l"></span></div><div class="dsec"><span class="sk sk-l w30"></span><span class="sk sk-card"></span></div></div></aside>
			</section>
		{:else}
			{@render children()}
		{/if}
	</div>
</div></div>
