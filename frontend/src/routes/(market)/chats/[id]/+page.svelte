<script lang="ts">
	import { goto, invalidateAll } from '$app/navigation';
	import { onMount, tick } from 'svelte';
	import Dialog from '$lib/ui/rfq/Dialog.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import Button from '$lib/ui/Button.svelte';
	import OfferDialog from '$lib/ui/chat/OfferDialog.svelte';
	import SampleDialog from '$lib/ui/chat/SampleDialog.svelte';
	import StatusChip from '$lib/ui/rfq/StatusChip.svelte';
	import { ApiFail, call, describe, upload } from '$lib/rfq/client';
	import { fmtDateTime, fmtMoney, fmtQty } from '$lib/rfq/format';
	import { clockTime, dayLabel, kb, tone, initials } from '$lib/chat/format';
	import { live } from '$lib/chat/live.svelte';
	import { toasts } from '$lib/market/state.svelte';
	import type { DealT, MessagePage, MessageT, OfferT } from '$lib/chat/types';
	import ArrowLeft from 'phosphor-svelte/lib/ArrowLeft';
	import PaperPlaneRight from 'phosphor-svelte/lib/PaperPlaneRight';
	import Paperclip from 'phosphor-svelte/lib/Paperclip';
	import Warning from 'phosphor-svelte/lib/Warning';
	import FileText from 'phosphor-svelte/lib/FileText';
	import SealCheck from 'phosphor-svelte/lib/SealCheck';
	import Package from 'phosphor-svelte/lib/Package';
	import Clock from 'phosphor-svelte/lib/Clock';
	import Tag from 'phosphor-svelte/lib/Tag';
	import Flask from 'phosphor-svelte/lib/Flask';
	import Check from 'phosphor-svelte/lib/Check';
	import Checks from 'phosphor-svelte/lib/Checks';
	import ArrowsLeftRight from 'phosphor-svelte/lib/ArrowsLeftRight';
	import Storefront from 'phosphor-svelte/lib/Storefront';
	import BellSlash from 'phosphor-svelte/lib/BellSlash';
	import Flag from 'phosphor-svelte/lib/Flag';
	import Prohibit from 'phosphor-svelte/lib/Prohibit';
	import X from 'phosphor-svelte/lib/X';
	import CurrencyCircleDollar from 'phosphor-svelte/lib/CurrencyCircleDollar';
	import SidebarSimple from 'phosphor-svelte/lib/SidebarSimple';
	import CaretDown from 'phosphor-svelte/lib/CaretDown';

	let { data } = $props();
	const t = $derived(data.thread);
	const READ_ECHO_MS = 600;

	// Messages: older pages loaded by hand, the latest page from the server, and sends still in flight.
	let older = $state<MessageT[]>([]);
	let hasMore = $state(false);
	let pending = $state<MessageT[]>([]);
	let loadingOlder = $state(false);
	$effect(() => {
		// A different conversation starts clean.
		void t.id;
		older = [];
		pending = [];
		hasMore = data.messages.has_more;
	});
	const all = $derived.by(() => {
		const known = new Set(data.messages.items.map((m) => m.client_id).filter(Boolean));
		const olderIds = new Set(older.map((m) => m.id));
		return [
			...older,
			...data.messages.items.filter((m) => !olderIds.has(m.id)),
			...pending.filter((p) => !known.has(p.client_id))
		];
	});
	const lastId = $derived(data.messages.items.at(-1)?.id ?? 0);

	let box: HTMLDivElement | undefined = $state();
	let stick = true;
	const onScroll = () => {
		if (box) stick = box.scrollHeight - box.scrollTop - box.clientHeight < 80;
	};
	$effect(() => {
		void all.length;
		if (stick) void tick().then(() => box && (box.scrollTop = box.scrollHeight));
	});

	async function loadOlder() {
		if (loadingOlder || !all.length) return;
		loadingOlder = true;
		const keep = box?.scrollHeight ?? 0;
		try {
			const first = all.find((m) => m.id > 0)?.id;
			const page = await call<MessagePage>('GET', `threads/${t.id}/messages?before=${first}&limit=30`);
			older = [...page.items, ...older];
			hasMore = page.has_more;
			await tick();
			if (box) box.scrollTop = box.scrollHeight - keep;
		} catch (e) {
			toasts.push(describe(e));
		} finally {
			loadingOlder = false;
		}
	}

	// ---- live updates
	let refreshTimer: ReturnType<typeof setTimeout> | undefined;
	let typing = $state(false);
	let typingTimer: ReturnType<typeof setTimeout> | undefined;
	function refreshSoon() {
		clearTimeout(refreshTimer);
		refreshTimer = setTimeout(() => void invalidateAll(), 120);
	}
	onMount(() => {
		const off = live.on((e) => {
			if (e.name === 'resync') return refreshSoon();
			if (e.data.thread_id !== t.id) return;
			if (e.name === 'typing') {
				typing = true;
				clearTimeout(typingTimer);
				typingTimer = setTimeout(() => (typing = false), 5000);
				return;
			}
			if (['message.new', 'offer.updated', 'thread.read', 'sample.updated'].includes(e.name)) {
				if (e.name === 'message.new') typing = false;
				refreshSoon();
			}
		});
		return () => {
			off();
			clearTimeout(refreshTimer);
			clearTimeout(typingTimer);
		};
	});

	// ---- read state: forward only, only while the tab is looked at
	let sentRead = 0;
	$effect(() => {
		const id = lastId;
		const tid = t.id;
		if (!id || id <= sentRead || document.visibilityState !== 'visible') return;
		const timer = setTimeout(() => {
			sentRead = id;
			void call('POST', `threads/${tid}/read`, { last_message_id: id }).then(() => live.refreshUnread()).catch(() => (sentRead = 0));
		}, READ_ECHO_MS);
		return () => clearTimeout(timer);
	});

	// ---- sending
	let text = $state('');
	let sending = $state(false);
	let lastTyping = 0;
	const field = $derived(t.status === 'closed' ? 'This conversation is closed.' : t.blocked_by_me ? 'You blocked this company. Unblock to send messages.' : t.blocked_me ? 'This company is not accepting messages from you.' : null);
	const maskedHint = $derived(/[\w.+-]+@[\w-]+\.[\w.]+|https?:\/\/|www\.|\+?\d[\d\s().-]{7,}\d/i.test(text) && !t.deal);

	function typed() {
		const now = Date.now();
		if (now - lastTyping < 3000 || !text.trim()) return;
		lastTyping = now;
		void call('POST', `threads/${t.id}/typing`).catch(() => undefined);
	}
	async function deliver(draft: MessageT) {
		try {
			await call('POST', `threads/${t.id}/messages`, { client_id: draft.client_id, body: draft.body });
			await invalidateAll();
			pending = pending.filter((p) => p.client_id !== draft.client_id);
		} catch (e) {
			pending = pending.map((p) => (p.client_id === draft.client_id ? { ...p, pending: false, failed: true } : p));
			if (e instanceof ApiFail && e.status !== 0 && e.status < 500) toasts.push(describe(e));
		}
	}
	async function send() {
		const body = text.trim();
		if (!body || sending || field) return;
		const draft: MessageT = {
			id: -(pending.length + 1), ref: '', type: 'text', body, masked: false, removed: false, from_me: true,
			created_at: new Date().toISOString(), offer: null, file: null, sample: null, client_id: crypto.randomUUID(), masked_warning: false, pending: true
		};
		pending = [...pending, draft];
		text = '';
		stick = true;
		sending = true;
		void deliver(draft).finally(() => (sending = false));
	}
	const retry = (m: MessageT) => {
		pending = pending.map((p) => (p.client_id === m.client_id ? { ...p, failed: false, pending: true } : p));
		void deliver(m);
	};
	const keydown = (e: KeyboardEvent) => {
		if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
			e.preventDefault();
			void send();
		}
	};

	let fileBusy = $state(false);
	async function attach(e: Event & { currentTarget: HTMLInputElement }) {
		const f = e.currentTarget.files?.[0];
		e.currentTarget.value = '';
		if (!f || fileBusy) return;
		if (f.size > 10_000_000) return void toasts.push('Choose a file up to 10 MB.');
		fileBusy = true;
		try {
			await upload(`threads/${t.id}/files?client_id=${crypto.randomUUID()}`, f);
			stick = true;
			await invalidateAll();
		} catch (err) {
			toasts.push(describe(err));
		} finally {
			fileBusy = false;
		}
	}
	async function openFile(id: string) {
		try {
			const l = await call<{ url: string }>('GET', `threads/${t.id}/files/${id}/link`);
			window.open(l.url, '_blank', 'noopener');
		} catch (err) {
			toasts.push(describe(err));
		}
	}
	async function remove(m: MessageT) {
		try {
			await call('DELETE', `threads/${t.id}/messages/${m.id}`);
			await invalidateAll();
		} catch (err) {
			toasts.push(describe(err));
		}
	}

	// ---- offers
	const pendingOffer = $derived(data.thread.price_history.find((o) => o.status === 'pending') ?? null);
	let counter = $state(false);
	let acceptFor = $state<OfferT | null>(null);
	let acceptOpen = $state(false);
	let acceptBusy = $state(false);
	let acceptErr = $state<string | null>(null);
	let acceptKey = '';
	function askAccept(o: OfferT) {
		acceptFor = o;
		acceptErr = null;
		acceptKey = crypto.randomUUID();
		acceptOpen = true;
	}
	async function accept() {
		if (!acceptFor || acceptBusy) return;
		acceptBusy = true;
		acceptErr = null;
		try {
			await call<DealT>('POST', `offers/${acceptFor.id}/accept`, { offer_hash: acceptFor.offer_hash }, { 'idempotency-key': acceptKey });
			acceptOpen = false;
			toasts.push('Offer accepted. The deal is agreed.');
			await invalidateAll();
		} catch (e) {
			acceptErr = describe(e);
			if (e instanceof ApiFail && ['OFFER_CHANGED', 'OFFER_EXPIRED'].includes(e.code)) await invalidateAll();
		} finally {
			acceptBusy = false;
		}
	}
	async function withdraw(o: OfferT) {
		try {
			await call('POST', `offers/${o.id}/withdraw`);
			toasts.push('Offer withdrawn');
			await invalidateAll();
		} catch (e) {
			toasts.push(describe(e));
		}
	}

	// ---- thread settings
	async function mute() {
		try {
			await call(t.muted ? 'DELETE' : 'PUT', `threads/${t.id}/mute`);
			await invalidateAll();
		} catch (e) {
			toasts.push(describe(e));
		}
	}
	let blockOpen = $state(false);
	let blockBusy = $state(false);
	async function block() {
		blockBusy = true;
		try {
			await call(t.blocked_by_me ? 'DELETE' : 'PUT', `companies/${t.other.id}/block`);
			blockOpen = false;
			toasts.push(t.blocked_by_me ? 'Company unblocked' : 'Company blocked');
			await invalidateAll();
		} catch (e) {
			toasts.push(describe(e));
		} finally {
			blockBusy = false;
		}
	}
	let reportOpen = $state(false);
	let reportWhy = $state('spam');
	let reportBusy = $state(false);
	async function report() {
		reportBusy = true;
		try {
			await call('POST', 'reports', { target_type: 'thread', target_id: t.id, reason: reportWhy });
			reportOpen = false;
			toasts.push('Thanks. We will look at this conversation.');
		} catch (e) {
			toasts.push(describe(e));
		} finally {
			reportBusy = false;
		}
	}

	const dayOf = (iso: string) => new Date(iso).toDateString();
	const showDay = (i: number) => i === 0 || dayOf(all[i].created_at) !== dayOf(all[i - 1].created_at);
	let drawer = $state(true);
	onMount(() => {
		if (matchMedia('(max-width:1280px)').matches) drawer = false;
	});
	let openOffers = $state<Record<string, boolean>>({});
	let sampleOpen = $state(false);
	let input: HTMLInputElement | undefined = $state();
	const quick = (msg: string) => {
		text = msg;
		input?.focus();
	};
	const latest = $derived([...data.thread.price_history].at(-1) ?? null);
	const mine = $derived([...data.thread.price_history].find((o) => o.from_me) ?? null);
	const product = $derived(t.rfq_product ?? t.subject ?? null);
	const qtyText = $derived(t.rfq_quantity ? fmtQty(t.rfq_quantity, t.rfq_unit) : null);
	const termsText = $derived(latest ? `${latest.incoterm}${latest.port ? ` ${latest.port}` : ''}` : null);
</script>

<section class="pane" class:p-open={drawer}>
	<div class="phd">
		<a class="ibtn back" href="/chats" aria-label="Back to conversations"><ArrowLeft size={20} aria-hidden="true" weight="duotone" /></a>
		<span class="avatar round sm {tone(t.other.name)}" aria-hidden="true">{initials(t.other.name)}</span>
		<div class="who">
			<h1>{#if t.other.slug}<a href="/s/{t.other.slug}">{t.other.name}</a>{:else}{t.other.name}{/if}{#if t.other.level >= 2}<SealCheck size={16} weight="fill" aria-label="Verified" />{/if}</h1>
			<p>{#if data.thread.other_online}<span class="dot"></span>online{:else}offline{/if}{#if t.rfq_number} · {t.rfq_number}{/if}</p>
		</div>
		{#if t.status === 'deal'}<StatusChip status="awarded" />{:else if t.status === 'closed'}<StatusChip status="closed" />{/if}
		<button type="button" class="ibtn" aria-label={drawer ? 'Hide deal info' : 'Show deal info'} aria-pressed={drawer} title={drawer ? 'Hide deal info' : 'Show deal info'} onclick={() => (drawer = !drawer)}><SidebarSimple size={22} aria-hidden="true" weight={drawer ? 'fill' : 'duotone'} /></button>
	</div>

	{#if product || latest}
		<div class="dealbar">
			<div class="dp">
				<span class="dpt"><Package size={22} aria-hidden="true" weight="duotone" /></span>
				<span class="dpn"><b>{product}</b><div class="xs">{[qtyText, termsText].filter(Boolean).join(' · ')}</div></span>
			</div>
			{#if mine || latest}
				<div class="dkb" aria-label="Price summary">
					{#if mine}<div class="dk"><span class="xs">{t.i_am === 'buyer' ? 'You bid' : 'Your offer'}</span><b>{fmtMoney(mine.price, mine.currency)}<small> / {mine.unit}</small></b></div>{/if}
					{#if latest}
						<div class="dk"><span class="xs">Latest offer</span><b class="hot">{fmtMoney(latest.price, latest.currency)}<small> / {latest.unit}</small></b></div>
						<div class="dk"><span class="xs">Total at offer</span><b>{fmtMoney(latest.total, latest.currency)}</b></div>
					{/if}
				</div>
				<div class="dkp">
					<button type="button" class="ibtn" aria-label="Price summary"><CurrencyCircleDollar size={22} weight="duotone" aria-hidden="true" /></button>
					<div class="dkp-c" role="tooltip">
						{#if mine}<div><span>{t.i_am === 'buyer' ? 'You bid' : 'Your offer'}</span><b>{fmtMoney(mine.price, mine.currency)} / {mine.unit}</b></div>{/if}
						{#if latest}<div><span>Latest offer</span><b>{fmtMoney(latest.price, latest.currency)} / {latest.unit}</b></div><div><span>Total at offer</span><b>{fmtMoney(latest.total, latest.currency)}</b></div>{/if}
					</div>
				</div>
			{/if}
		</div>
	{/if}

	<div class="msgs" bind:this={box} onscroll={onScroll} role="log" aria-live="polite" aria-label="Messages">
		{#if hasMore}<button type="button" class="btn btn-t sm" onclick={loadOlder} disabled={loadingOlder}>{loadingOlder ? 'Loading' : 'Load earlier messages'}</button>{/if}
		{#each all as m, i (m.client_id && m.id < 0 ? m.client_id : m.id)}
			{#if showDay(i)}<div class="dchip">{dayLabel(m.created_at)}</div>{/if}
			{#if m.type === 'system'}
				<div class="dchip note">{m.body}</div>
			{:else if m.type === 'offer' && m.offer}
				{@const o = m.offer}
				<div class="bub offerb" class:out={o.from_me} class:in={!o.from_me}>
					<div class="oh"><span><Tag size={16} aria-hidden="true" weight="duotone" />Offer</span><span class="tag" class:n={o.status === 'accepted'} class:w={o.status === 'pending'}>{o.status === 'pending' ? (o.from_me ? 'Sent' : 'Awaiting reply') : o.status}</span></div>
					<div class="ob">
						<div class="pr"><span class="l">{o.from_me ? 'Your offer' : t.other.name}</span><b>{fmtMoney(o.price, o.currency)}<small> / {o.unit}</small></b></div>
						<div class="ms">{[fmtQty(o.qty, o.unit), o.incoterm + (o.port ? ` ${o.port}` : ''), o.payment_terms, o.lead_time_days !== null ? `${o.lead_time_days} days` : null].filter(Boolean).join(' · ')}</div>
						{#if o.note}<p class="sm" style="margin-top:8px">{o.note}</p>{/if}
						{#if o.status === 'pending' && t.status !== 'closed' && t.status !== 'deal'}
							<div class="act">
								{#if o.from_me}
									<Button variant="outline" size="sm" onclick={() => void withdraw(o)}>Withdraw</Button>
								{:else}
									<Button size="sm" onclick={() => askAccept(o)}>Accept</Button>
									<Button variant="outline" size="sm" onclick={() => (counter = true)}>Counter</Button>
								{/if}
							</div>
						{/if}
					</div>
					<div class="tm">{clockTime(m.created_at)}</div>
				</div>
			{:else if m.type === 'sample' && m.sample}
				<div class="bub offerb" class:out={m.from_me} class:in={!m.from_me}>
					<div class="oh"><span><Flask size={16} aria-hidden="true" weight="duotone" />Sample request</span><span class="tag">{m.sample.status}</span></div>
					<div class="ob">
						<div class="ms" style="margin-top:0">{fmtQty(m.sample.qty, m.sample.unit)} of {m.sample.product_title ?? 'a product'} ({m.sample.type})</div>
						<div class="act"><a class="btn btn-o btn-sm" href="/samples/{m.sample.id}">Open request</a></div>
					</div>
					<div class="tm">{clockTime(m.created_at)}</div>
				</div>
			{:else if m.type === 'file' && m.file}
				<button type="button" class="bub filebub" class:out={m.from_me} class:in={!m.from_me} onclick={() => void openFile(m.file!.id)}>
					<span class="fi"><FileText size={22} aria-hidden="true" weight="duotone" /></span>
					<span class="grow"><b>{m.file.name ?? 'File'}</b><span class="xs">{kb(m.file.size_bytes)} · {clockTime(m.created_at)}</span></span>
				</button>
			{:else}
				<div class="bub" class:out={m.from_me} class:in={!m.from_me} class:failed={m.failed}>
					{#if m.removed}<em>This message was removed.</em>{:else}<span class="bt">{m.body}</span>{/if}
					<div class="tm">
						{clockTime(m.created_at)}
						{#if m.pending}· Sending{/if}
						{#if m.from_me && !m.pending && !m.failed && m.id > 0}<span class="rd" aria-label={m.id <= data.messages.other_last_read_id ? 'Read' : 'Sent'}>{#if m.id <= data.messages.other_last_read_id}<Checks size={16} aria-hidden="true" />{:else}<Check size={16} aria-hidden="true" />{/if}</span>{/if}
						{#if m.from_me && !m.removed && m.id > 0 && Date.now() - new Date(m.created_at).getTime() < 300_000}<button type="button" class="linkbtn" onclick={() => void remove(m)}>Remove</button>{/if}
					</div>
					{#if m.failed}<div class="ch-warn"><Warning size={13} aria-hidden="true" weight="duotone" /> Not sent. <button type="button" class="linkbtn" onclick={() => retry(m)}>Try again</button></div>{/if}
					{#if m.masked_warning}<div class="ch-warn"><Warning size={13} aria-hidden="true" weight="duotone" /> Contact details were hidden. They show after the deal is agreed.</div>{/if}
				</div>
			{/if}
		{/each}
		{#if typing}<div class="typing"><span class="dot"></span>typing…</div>{/if}
	</div>

	{#if field}
		<div class="closed">{field}</div>
	{:else}
		<form class="compose" onsubmit={(e) => { e.preventDefault(); void send(); }}>
			<div class="qr">
				{#if pendingOffer && !pendingOffer.from_me}<button type="button" class="pri" onclick={() => askAccept(pendingOffer!)}><Check size={14} weight="bold" aria-hidden="true" />Accept {fmtMoney(pendingOffer.price, pendingOffer.currency)}</button>{/if}
				{#if !t.deal}<button type="button" onclick={() => (counter = true)}><ArrowsLeftRight size={14} aria-hidden="true" weight="duotone" />{pendingOffer && !pendingOffer.from_me ? 'Counter offer' : 'Make an offer'}</button>{/if}
				{#if t.i_am === 'buyer' && t.other.slug}<button type="button" onclick={() => (sampleOpen = true)}><Flask size={14} aria-hidden="true" weight="duotone" />Ask for a sample</button>{/if}
				<button type="button" onclick={() => quick('Could you please share the latest lab report for this lot?')}><FileText size={14} aria-hidden="true" weight="duotone" />Request lab report</button>
			</div>
			<div class="box">
				<input bind:this={input} bind:value={text} maxlength="2000" placeholder="Type a message" aria-label="Message" oninput={typed} onkeydown={keydown} />
				<label class="ci" aria-label="Attach a file"><Paperclip size={22} aria-hidden="true" weight="duotone" /><input type="file" hidden accept="application/pdf,image/png,image/jpeg,image/webp" onchange={attach} disabled={fileBusy} /></label>
				{#if !t.deal && !pendingOffer}<button type="button" class="ci" aria-label="Make an offer" onclick={() => (counter = true)}><Tag size={22} aria-hidden="true" weight="duotone" /></button>{/if}
			</div>
			<button type="submit" class="sendb" disabled={!text.trim() || sending} aria-label="Send"><PaperPlaneRight size={22} weight="fill" aria-hidden="true" /></button>
			{#if maskedHint}<p class="hint">Phone numbers, emails and links are hidden until a deal is agreed.</p>{/if}
		</form>
	{/if}

	<button type="button" class="scrim" class:open={drawer} aria-label="Close deal info" tabindex="-1" onclick={() => (drawer = false)}></button>
	<aside class="drawer" class:open={drawer} aria-label="Deal info" aria-hidden={!drawer}>
		<div class="dh"><button type="button" class="ibtn" aria-label="Close" onclick={() => (drawer = false)}><X size={20} aria-hidden="true" weight="bold" /></button><b>Deal info</b></div>
		<div class="dscroll">
			<div class="prof">
				<span class="avatar round {tone(t.other.name)}" aria-hidden="true">{initials(t.other.name)}</span>
				<div><h3>{t.other.name}</h3>{#if t.other.city || t.other.country}<div class="muted sm">{[t.other.city, t.other.country].filter(Boolean).join(', ')}</div>{/if}</div>
				{#if t.other.level > 0}<div class="row"><span class="tag n"><SealCheck size={13} weight="fill" aria-hidden="true" />Verified</span><span class="tag">Level {t.other.level}</span></div>{/if}
				<div class="row">
					{#if t.other.slug}<a class="btn btn-o btn-sm" href="/s/{t.other.slug}"><Storefront size={16} aria-hidden="true" weight="duotone" />Store</a>{/if}
					<button type="button" class="btn btn-o btn-sm" onclick={mute}><BellSlash size={16} aria-hidden="true" weight="duotone" />{t.muted ? 'Unmute' : 'Mute'}</button>
				</div>
			</div>
			{#if latest || t.deal}
				{@const d = t.deal ?? latest}
				<div class="dsec"><b>Deal terms</b>
					<div class="kv2 vert">
						{#if product}<div><span>Product</span><b>{product}{qtyText ? `, ${qtyText}` : ''}</b></div>{/if}
						{#if d}<div><span>{t.deal ? 'Agreed price' : 'Last price'}</span><b>{fmtMoney(d.price, d.currency)} / {d.unit}</b></div>
						<div><span>Incoterm</span><b>{d.incoterm}{d.port ? ` ${d.port}` : ''}</b></div>{/if}
						{#if latest?.payment_terms}<div><span>Payment</span><b>{latest.payment_terms}</b></div>{/if}
						{#if latest && latest.lead_time_days !== null}<div><span>Lead time</span><b>{latest.lead_time_days} days</b></div>{/if}
						{#if latest}<div><span>Valid until</span><b>{fmtDateTime(latest.valid_until)}</b></div>{/if}
					</div>
				</div>
			{/if}
			{#if data.thread.price_history.length}
				<div class="dsec"><div class="head2"><b>Offers</b><span class="muted sm">{data.thread.price_history.length}</span></div>
					<div class="offl">
						{#each [...data.thread.price_history].reverse() as o, i (o.id)}
							{@const isOpen = openOffers[o.id] ?? i === 0}
							<div class="oc" class:mine={o.from_me} class:open={isOpen}>
								<button type="button" class="oc-h2" aria-expanded={isOpen} onclick={() => (openOffers = { ...openOffers, [o.id]: !isOpen })}>
									<span class="oc-s"><span class="oc-who">{o.from_me ? 'You' : t.other.name}</span><b>{fmtMoney(o.price, o.currency)}<small> / {o.unit}</small></b></span>
									<span class="tag" class:n={o.status === 'accepted'} class:w={o.status === 'pending'}>{o.status}</span>
									<CaretDown size={14} weight="bold" class="oc-c" aria-hidden="true" />
								</button>
								<div class="oc-body"><div class="oc-in">
									<dl>
										<dt>Quantity</dt><dd>{fmtQty(o.qty, o.unit)}</dd>
										<dt>Total</dt><dd>{fmtMoney(o.total, o.currency)}</dd>
										<dt>Incoterm</dt><dd>{o.incoterm}{o.port ? `, ${o.port}` : ''}</dd>
										{#if o.payment_terms}<dt>Payment</dt><dd>{o.payment_terms}</dd>{/if}
										{#if o.lead_time_days !== null}<dt>Lead time</dt><dd>{o.lead_time_days} days</dd>{/if}
										<dt>Valid until</dt><dd>{fmtDateTime(o.valid_until)}</dd>
									</dl>
									{#if o.note}<p class="oc-n">{o.note}</p>{/if}
								</div></div>
							</div>
						{/each}
					</div>
				</div>
			{/if}
			<div class="dsec"><div class="head2"><b>Documents</b><span class="muted sm">{data.thread.files.length}</span></div>
				{#each data.thread.files as f (f.id)}
					<button type="button" class="file" onclick={() => void openFile(f.id)}><span class="fi"><FileText size={18} aria-hidden="true" weight="duotone" /></span><span class="grow"><b>{f.name ?? 'File'}</b><span class="xs muted">{kb(f.size_bytes)}</span></span></button>
				{:else}<p class="muted sm" style="margin-top:6px">No files shared yet.</p>{/each}
			</div>
			<div class="dsec">
				<button type="button" class="bad-l" onclick={() => { drawer = false; reportOpen = true; }}><Flag size={18} aria-hidden="true" weight="duotone" />Report this {t.i_am === 'buyer' ? 'seller' : 'buyer'}</button>
				<button type="button" class="bad-l" onclick={() => { drawer = false; blockOpen = true; }}><Prohibit size={18} aria-hidden="true" weight="duotone" />{t.blocked_by_me ? 'Unblock' : 'Block'}</button>
				<p class="hint" style="font-size:12px;color:var(--muted)">Keep payments and documents on Saudaro. We cannot help with off-platform deals.</p>
			</div>
		</div>
	</aside>
</section>

<OfferDialog bind:open={counter} threadId={t.id} base={pendingOffer && !pendingOffer.from_me ? pendingOffer : null} fallback={{ qty: t.rfq_quantity, unit: t.rfq_unit }} onsent={() => { stick = true; void invalidateAll(); }} />

<SampleDialog bind:open={sampleOpen} storeSlug={t.other.slug} storeName={t.other.name} hint={product} onsent={() => { stick = true; void invalidateAll(); }} />

<Dialog bind:open={acceptOpen} title="Accept this offer?" busy={acceptBusy}>
	<div class="body">
		{#if acceptErr}<Alert variant="error">{acceptErr}</Alert>{/if}
		{#if acceptFor}
			<dl class="kv">
				<dt>Price</dt><dd>{fmtMoney(acceptFor.price, acceptFor.currency)} / {acceptFor.unit}</dd>
				<dt>Quantity</dt><dd>{fmtQty(acceptFor.qty, acceptFor.unit)}</dd>
				<dt>Total</dt><dd><b>{fmtMoney(acceptFor.total, acceptFor.currency)}</b></dd>
				<dt>Terms</dt><dd>{acceptFor.incoterm}{acceptFor.port ? `, ${acceptFor.port}` : ''}{acceptFor.payment_terms ? `, ${acceptFor.payment_terms}` : ''}</dd>
			</dl>
		{/if}
		<p class="muted sm">Accepting agrees these terms with {t.other.name}. Contact details are then shared, and the deal cannot be changed here.</p>
	</div>
	<footer>
		<Button variant="outline" onclick={() => (acceptOpen = false)} disabled={acceptBusy}>Not yet</Button>
		<Button onclick={accept} loading={acceptBusy}>Accept offer</Button>
	</footer>
</Dialog>

<Dialog bind:open={blockOpen} title={t.blocked_by_me ? 'Unblock this company?' : 'Block this company?'} busy={blockBusy}>
	<div class="body"><p>{t.blocked_by_me ? 'You can message each other again.' : 'Neither side can message or send offers while blocked. Old messages stay readable.'}</p></div>
	<footer><Button variant="outline" onclick={() => (blockOpen = false)} disabled={blockBusy}>Cancel</Button><Button onclick={block} loading={blockBusy}>{t.blocked_by_me ? 'Unblock' : 'Block'}</Button></footer>
</Dialog>

<Dialog bind:open={reportOpen} title="Report this conversation" busy={reportBusy}>
	<div class="body">
		<label class="lbl" for="why">Reason</label>
		<div class="inp sel"><select id="why" bind:value={reportWhy}><option value="spam">Spam</option><option value="fake">Fake or misleading</option><option value="offensive">Offensive</option><option value="ip_violation">Rights violation</option><option value="other">Something else</option></select></div>
	</div>
	<footer><Button variant="outline" onclick={() => (reportOpen = false)} disabled={reportBusy}>Cancel</Button><Button onclick={report} loading={reportBusy}>Send report</Button></footer>
</Dialog>

<svelte:head><title>{t.other.name} · Chats</title></svelte:head>
