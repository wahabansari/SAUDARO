<script lang="ts">
	import { goto, invalidateAll } from '$app/navigation';
	import { onMount, tick } from 'svelte';
	import Dialog from '$lib/ui/rfq/Dialog.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import Button from '$lib/ui/Button.svelte';
	import OfferDialog from '$lib/ui/chat/OfferDialog.svelte';
	import StatusChip from '$lib/ui/rfq/StatusChip.svelte';
	import { ApiFail, call, describe, upload } from '$lib/rfq/client';
	import { fmtDateTime, fmtMoney, fmtQty } from '$lib/rfq/format';
	import { clockTime, dayLabel, kb } from '$lib/chat/format';
	import { live } from '$lib/chat/live.svelte';
	import { toasts } from '$lib/market/state.svelte';
	import type { DealT, MessagePage, MessageT, OfferT } from '$lib/chat/types';
	import ArrowLeft from 'phosphor-svelte/lib/ArrowLeft';
	import PaperPlaneRight from 'phosphor-svelte/lib/PaperPlaneRight';
	import Paperclip from 'phosphor-svelte/lib/Paperclip';
	import Warning from 'phosphor-svelte/lib/Warning';
	import FileText from 'phosphor-svelte/lib/FileText';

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
		refreshTimer = setTimeout(() => void invalidateAll(), 250);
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
		await deliver(draft);
		sending = false;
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
	const fromThem = $derived(t.i_am === 'buyer' ? 'the store' : 'the buyer');
</script>

<div class="ch-top">
	<a class="ibtn ch-back" href="/chats" aria-label="Back to conversations"><ArrowLeft size={18} aria-hidden="true" /></a>
	<span class="ch-av" aria-hidden="true">{t.other.name.slice(0, 1).toUpperCase()}</span>
	<div class="grow">
		<h1>{#if t.other.slug}<a href="/s/{t.other.slug}">{t.other.name}</a>{:else}{t.other.name}{/if}</h1>
		<p>{t.subject ?? 'Conversation'}{#if t.rfq_number} · {t.rfq_number}{/if}{#if data.thread.other_online} · <span class="ok">Online</span>{/if}</p>
	</div>
	{#if t.status === 'deal'}<StatusChip status="awarded" />{:else if t.status === 'closed'}<StatusChip status="closed" />{/if}
</div>

<div class="ch-body-grid ch-3-inner">
	<div class="col ch-center">
		<div class="ch-msgs" bind:this={box} onscroll={onScroll} role="log" aria-live="polite" aria-label="Messages">
			{#if hasMore}<button type="button" class="btn btn-t sm" onclick={loadOlder} disabled={loadingOlder}>{loadingOlder ? 'Loading' : 'Load earlier messages'}</button>{/if}
			{#each all as m, i (m.client_id && m.id < 0 ? m.client_id : m.id)}
				{#if showDay(i)}<div class="ch-sys">{dayLabel(m.created_at)}</div>{/if}
				{#if m.type === 'system'}
					<div class="ch-sys">{m.body}</div>
				{:else if m.type === 'offer' && m.offer}
					{@const o = m.offer}
					<div class="ch-offer" class:me={o.from_me}>
						<div class="row g8"><b>{o.from_me ? 'Your offer' : 'Offer'}</b><span class="chip" class:ok={o.status === 'accepted'}>{o.status}</span></div>
						<div class="pr">{fmtMoney(o.price, o.currency)} <small class="muted">/ {o.unit}</small></div>
						<dl>
							<dt>Quantity</dt><dd>{fmtQty(o.qty, o.unit)}</dd>
							<dt>Total</dt><dd>{fmtMoney(o.total, o.currency)}</dd>
							<dt>Incoterm</dt><dd>{o.incoterm}{o.port ? `, ${o.port}` : ''}</dd>
							{#if o.payment_terms}<dt>Payment</dt><dd>{o.payment_terms}</dd>{/if}
							{#if o.lead_time_days !== null}<dt>Lead time</dt><dd>{o.lead_time_days} days</dd>{/if}
							<dt>Valid until</dt><dd>{fmtDateTime(o.valid_until)}</dd>
						</dl>
						{#if o.note}<p class="sm">{o.note}</p>{/if}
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
						<small class="muted">{clockTime(m.created_at)}</small>
					</div>
				{:else if m.type === 'sample' && m.sample}
					<div class="ch-offer" class:me={m.from_me}>
						<b>Sample request</b>
						<p class="sm">{fmtQty(m.sample.qty, m.sample.unit)} of {m.sample.product_title ?? 'a product'} ({m.sample.type})</p>
						<span class="chip">{m.sample.status}</span>
						<a class="sm" href="/samples/{m.sample.id}">Open request</a>
					</div>
				{:else if m.type === 'file' && m.file}
					<div class="ch-b" class:me={m.from_me}>
						<button type="button" class="linkbtn" onclick={() => void openFile(m.file!.id)}><FileText size={16} aria-hidden="true" /> {m.file.name ?? 'File'}</button>
						<small>{kb(m.file.size_bytes)} · {clockTime(m.created_at)}</small>
					</div>
				{:else}
					<div class="ch-b" class:me={m.from_me} class:failed={m.failed}>
						{#if m.removed}<em>This message was removed.</em>{:else}{m.body}{/if}
						<small>
							{clockTime(m.created_at)}
							{#if m.from_me && !m.pending && !m.failed && m.id > 0}· {m.id <= data.messages.other_last_read_id ? 'Read' : 'Sent'}{/if}
							{#if m.pending}· Sending{/if}
							{#if m.from_me && !m.removed && m.id > 0 && Date.now() - new Date(m.created_at).getTime() < 300_000}· <button type="button" class="linkbtn" onclick={() => void remove(m)}>Remove</button>{/if}
						</small>
						{#if m.failed}<div class="ch-warn"><Warning size={13} aria-hidden="true" /> Not sent. <button type="button" class="linkbtn" onclick={() => retry(m)}>Try again</button></div>{/if}
						{#if m.masked_warning}<div class="ch-warn"><Warning size={13} aria-hidden="true" /> Contact details were hidden. They show after the deal is agreed.</div>{/if}
					</div>
				{/if}
			{/each}
		</div>
		<div class="ch-typing" aria-live="polite">{typing ? `${t.other.name} is typing…` : ''}</div>
		{#if field}
			<div class="pad"><Alert variant="info">{field}</Alert></div>
		{:else}
			<form class="ch-compose" onsubmit={(e) => { e.preventDefault(); void send(); }}>
				<label class="ibtn" aria-label="Attach a file"><Paperclip size={18} aria-hidden="true" /><input type="file" hidden accept="application/pdf,image/png,image/jpeg,image/webp" onchange={attach} disabled={fileBusy} /></label>
				<textarea bind:value={text} rows="1" maxlength="2000" placeholder="Write a message" aria-label="Message" oninput={typed} onkeydown={keydown}></textarea>
				{#if !t.deal && !pendingOffer}<Button variant="outline" onclick={() => (counter = true)}>Make offer</Button>{/if}
				<Button type="submit" disabled={!text.trim() || sending} loading={sending}><PaperPlaneRight size={16} aria-hidden="true" /><span class="sr">Send</span></Button>
			</form>
			{#if maskedHint}<p class="ch-warn pad">Phone numbers, emails and links are hidden until a deal is agreed.</p>{/if}
		{/if}
	</div>

	<aside class="ch-side" aria-label="Conversation details">
		{#if t.deal}
			<div class="card pad">
				<b>Deal agreed</b>
				<p>{fmtMoney(t.deal.price, t.deal.currency)} / {t.deal.unit}</p>
				<p>{fmtQty(t.deal.qty, t.deal.unit)} · {t.deal.incoterm}{t.deal.port ? `, ${t.deal.port}` : ''}</p>
				<p><b>{fmtMoney(t.deal.total, t.deal.currency)}</b> total</p>
				<small class="muted">Agreed {fmtDateTime(t.deal.agreed_at)}</small>
			</div>
		{/if}
		{#if t.rfq_id}
			<div><b>RFQ</b><p>{t.rfq_product ?? t.subject}{#if t.rfq_quantity} · {fmtQty(t.rfq_quantity, t.rfq_unit)}{/if}</p>
				<a href={t.i_am === 'buyer' ? `/rfqs/${t.rfq_id}` : `/board/${t.rfq_number}`}>{t.rfq_number}</a></div>
		{/if}
		{#if data.thread.price_history.length}
			<div>
				<b>Price history</b>
				<ul class="plain">
					{#each [...data.thread.price_history].reverse() as o (o.id)}
						<li>{fmtMoney(o.price, o.currency)} <small class="muted">{o.from_me ? 'you' : fromThem} · {o.status}</small></li>
					{/each}
				</ul>
			</div>
		{/if}
		{#if data.thread.files.length}
			<div><b>Files</b>
				<ul class="plain">{#each data.thread.files as f (f.id)}<li><button type="button" class="linkbtn" onclick={() => void openFile(f.id)}>{f.name ?? 'File'}</button> <small class="muted">{kb(f.size_bytes)}</small></li>{/each}</ul>
			</div>
		{/if}
		<div class="col g8">
			<button type="button" class="btn btn-o sm" onclick={mute}>{t.muted ? 'Unmute notifications' : 'Mute notifications'}</button>
			<button type="button" class="btn btn-o sm" onclick={() => (blockOpen = true)}>{t.blocked_by_me ? 'Unblock company' : 'Block company'}</button>
			<button type="button" class="btn btn-t sm" onclick={() => (reportOpen = true)}>Report conversation</button>
		</div>
	</aside>
</div>

<OfferDialog bind:open={counter} threadId={t.id} base={pendingOffer && !pendingOffer.from_me ? pendingOffer : null} fallback={{ qty: t.rfq_quantity, unit: t.rfq_unit }} onsent={() => { stick = true; void invalidateAll(); }} />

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
