<script lang="ts">
	import { goto, invalidateAll } from '$app/navigation';
	import { onMount } from 'svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	import Button from '$lib/ui/Button.svelte';
	import { call, describe } from '$lib/rfq/client';
	import { live } from '$lib/chat/live.svelte';
	import { relTime } from '$lib/chat/format';
	import { toasts } from '$lib/market/state.svelte';
	import type { NotificationPage, NotificationT } from '$lib/chat/types';
	import Bell from 'phosphor-svelte/lib/Bell';

	let { data } = $props();
	let more = $state<NotificationT[]>([]);
	let cursor = $state<string | null>(null);
	$effect(() => {
		more = [];
		cursor = data.list.next_cursor;
	});
	const items = $derived([...data.list.items, ...more]);
	let busy = $state(false);

	async function loadMore() {
		if (!cursor || busy) return;
		busy = true;
		try {
			const p = await call<NotificationPage>('GET', `notifications?cursor=${encodeURIComponent(cursor)}${data.only ? '&unread=true' : ''}`);
			more = [...more, ...p.items];
			cursor = p.next_cursor;
		} catch (e) {
			toasts.push(describe(e));
		} finally {
			busy = false;
		}
	}
	async function readAll() {
		busy = true;
		try {
			await call('POST', 'notifications/read', { all: true });
			await invalidateAll();
			void live.refreshUnread();
		} catch (e) {
			toasts.push(describe(e));
		} finally {
			busy = false;
		}
	}
	async function open(n: NotificationT) {
		if (!n.read) {
			await call('POST', 'notifications/read', { ids: [n.id] }).catch(() => undefined);
			void live.refreshUnread();
		}
		if (n.link) void goto(n.link);
		else void invalidateAll();
	}
	onMount(() => live.on((e) => ['notification.new', 'resync'].includes(e.name) && void invalidateAll()));
</script>

<Meta title="Notifications" description="Updates about your RFQs, chats, offers and samples." noindex />

<div class="rq-page"><div class="wrap" style="max-width:760px">
	<div class="rq-head">
		<div><h1>Notifications</h1><p>{data.list.unread ? `${data.list.unread} unread` : 'You are all caught up.'}</p></div>
		<div class="row g8">
			<a class="btn btn-o" href={data.only ? '/notifications' : '/notifications?unread=1'}>{data.only ? 'Show all' : 'Unread only'}</a>
			<Button variant="outline" onclick={readAll} disabled={busy || !data.list.unread}>Mark all read</Button>
		</div>
	</div>
	{#if !items.length}
		<div class="card rq-empty"><Bell size={36} weight="duotone" aria-hidden="true" /><h2>Nothing here yet</h2><p>New quotations, messages, offers and sample updates show up here. Choose which ones also reach your email in your account settings.</p><a class="btn btn-o" href="/account/notifications">Notification settings</a></div>
	{:else}
		<ul class="sm-list">
			{#each items as n (n.id)}
				<li><button type="button" class="nt-row w100" class:unread={!n.read} onclick={() => void open(n)}>
					<span class="grow" style="text-align:left"><b>{n.title}</b>{#if n.body_short}<small class="muted" style="display:block">{n.body_short}</small>{/if}</span>
					<small class="muted">{relTime(n.created_at)}</small>
				</button></li>
			{/each}
		</ul>
		{#if cursor}<div style="text-align:center;margin-top:16px"><Button variant="outline" onclick={loadMore} loading={busy}>Show more</Button></div>{/if}
	{/if}
</div></div>
