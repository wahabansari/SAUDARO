<script lang="ts">
	import { goto, invalidateAll } from '$app/navigation';
	import { page } from '$app/state';
	import { onMount } from 'svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	import { live } from '$lib/chat/live.svelte';
	import { relTime } from '$lib/chat/format';
	import MagnifyingGlass from 'phosphor-svelte/lib/MagnifyingGlass';

	let { data, children } = $props();
	const c = $derived(data.threads.counts);
	const tabs = $derived([
		{ id: 'all', label: 'All', n: c.all },
		{ id: 'unread', label: 'Unread', n: c.unread },
		{ id: 'offers', label: 'Offers', n: c.offers },
		{ id: 'orders', label: 'Orders', n: c.orders }
	]);
	const open = $derived(Boolean(page.params.id));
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
	<div class="ch-shell" class:open>
		<section class="ch-list" aria-label="Conversations">
			<header>
				<div class="inp sm"><MagnifyingGlass size={16} aria-hidden="true" /><input type="search" placeholder="Search chats" aria-label="Search chats" bind:value={text} oninput={typed} maxlength="80" /></div>
				<div class="tabs rq-tabs" role="tablist" aria-label="Filter conversations">
					{#each tabs as t (t.id)}
						<button type="button" role="tab" aria-selected={data.tab === t.id} class:on={data.tab === t.id} onclick={() => go(t.id, text)}>{t.label}{#if t.n}<span class="n">{t.n}</span>{/if}</button>
					{/each}
				</div>
			</header>
			<ul class="ch-rows">
				{#each data.threads.items as t (t.id)}
					<li>
						<a class="ch-row" class:on={page.params.id === t.id} href="/chats/{t.id}" aria-current={page.params.id === t.id ? 'page' : undefined}>
							<span class="ch-av" aria-hidden="true">{t.other.name.slice(0, 1).toUpperCase()}</span>
							<span class="grow">
								<b>{t.other.name}</b>
								<small>{t.subject ?? 'Conversation'}</small>
								<small>{t.last_message?.preview ?? 'No messages yet'}</small>
							</span>
							<span class="col">
								<span class="tm">{t.last_message ? relTime(t.last_message.at) : ''}</span>
								{#if t.unread}<span class="un" aria-label="{t.unread} unread">{t.unread}</span>{/if}
							</span>
						</a>
					</li>
				{:else}
					<li class="muted pad">{data.q || data.tab !== 'all' ? 'No conversations match.' : 'No conversations yet. Send a quotation or message a store to start one.'}</li>
				{/each}
			</ul>
		</section>
		<section class="ch-main">{@render children()}</section>
	</div>
</div></div>
