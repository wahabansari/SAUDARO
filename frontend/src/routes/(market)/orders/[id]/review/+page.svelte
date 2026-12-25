<script lang="ts">
	import { goto } from '$app/navigation';
	import Star from 'phosphor-svelte/lib/Star';
	import Meta from '$lib/ui/market/Meta.svelte';
	import Button from '$lib/ui/Button.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import Field from '$lib/ui/rfq/FormField.svelte';
	import ConfirmDialog from '$lib/ui/orders/ConfirmDialog.svelte';
	import FileDrop from '$lib/ui/orders/FileDrop.svelte';
	import { Act } from '$lib/orders/act.svelte';
	import { REVIEW_REASON, longDate } from '$lib/orders/format';
	import { toasts } from '$lib/market/state.svelte';

	let { data } = $props();
	const o = $derived(data.d.order);
	const r = $derived(data.review);
	const rv = $derived(r.review);
	const admin = $derived(data.role === 'owner' || data.role === 'admin');
	const published = $derived(rv?.status === 'published');
	const STEPS = ['Rate the deal', 'Your review', 'Publishing'];
	const RATINGS: Array<['quality' | 'as_described' | 'communication' | 'shipping_time', string, string]> = [
		['quality', 'Quality', 'How good were the goods?'], ['as_described', 'As described', 'Did it match the listing and the samples?'],
		['communication', 'Communication', 'Was the store clear and quick to answer?'], ['shipping_time', 'Shipping time', 'Did it arrive when promised?']
	];
	const act = new Act();
	const pub = new Act();
	let step = $state(0);
	let editing = $state(false);
	let vals = $state({ quality: rv?.quality ?? 0, as_described: rv?.as_described ?? 0, communication: rv?.communication ?? 0, shipping_time: rv?.shipping_time ?? 0 });
	let again = $state(rv?.would_order_again ?? '');
	let title = $state(rv?.title ?? '');
	let body = $state(rv?.body ?? '');
	let showName = $state(rv?.show_name ?? true);
	let photos = $state<Array<{ token: string; name: string }>>([]);
	let ptoken = $state<string | null>(null);
	let pname = $state<string | null>(null);
	let local = $state<Record<string, string>>({});
	let sure = $state(false);
	let heading = $state<HTMLElement>();
	const errors = $derived<Record<string, string>>({ ...local, ...act.fields, ...(act.code === 'REVIEW_CONTACT_INFO' ? { body: 'Remove phone numbers, emails and links.' } : {}) });
	const left = $derived(rv?.published_at ? Math.max(0, 24 * 3_600_000 - (new Date(data.d.server_time).getTime() - new Date(rv.published_at).getTime())) : 0);

	function check(n: number): boolean {
		local = {};
		if (n === 0) {
			for (const [k, l] of RATINGS) if (!vals[k]) local[k] = `Rate the ${l.toLowerCase()}.`;
			if (!again) local.would_order_again = 'Choose yes, maybe or no.';
		}
		if (n === 1) {
			if (title.trim().length < 5 || title.trim().length > 80) local.title = 'Write 5 to 80 characters.';
			if (body.trim().length < 20 || body.trim().length > 2000) local.body = 'Write 20 to 2000 characters.';
		}
		return !Object.keys(local).length;
	}
	const payload = () => ({ ...vals, would_order_again: again || null, title: title.trim(), body: body.trim(), show_name: showName, photo_tokens: photos.map((p) => p.token) });
	function go(n: number) {
		step = n;
		void Promise.resolve().then(() => heading?.focus());
	}
	async function next() {
		if (!check(step)) return;
		if (!(await act.run('PUT', `orders/${o.id}/review`, payload(), step === 1 ? 'Draft saved' : undefined))) return;
		go(step + 1);
	}
	async function publish() {
		if (editing && rv?.public_id) {
			const ok = await pub.run('PATCH', `reviews/${rv.public_id}`, payload(), 'Review updated');
			if (ok) [sure, editing] = [false, false];
			return;
		}
		if (await pub.run('POST', `orders/${o.id}/review/publish`, undefined, 'Your review is public')) sure = false;
	}
	function addPhoto() {
		if (ptoken && pname) photos = [...photos, { token: ptoken, name: pname }];
		ptoken = pname = null;
	}
	async function saveDraft() {
		if (await act.run('PUT', `orders/${o.id}/review`, payload(), 'Draft saved')) void goto(`/orders/${o.id}`);
	}
	function start() {
		editing = true;
		step = 0;
	}
</script>

<Meta title="Review · {o.number}" description="Review an order." noindex />

<div class="rq-page od-page"><div class="wrap" style="max-width:1100px">
	<div class="ph">
	<nav class="crumb" aria-label="Breadcrumb"><a href="/orders">Orders</a><span aria-hidden="true">›</span><a href="/orders/{o.id}">{o.number}</a><span aria-hidden="true">›</span><b>Review</b></nav>
	<div class="od-head"><div><h1>Review {o.counterparty.store_name}</h1><p>{o.number} · {o.product_title}</p></div></div>
	</div>

	{#if !r.eligible && !published}
		<div class="card rq-empty"><h2>You cannot review this order yet</h2><p>{REVIEW_REASON[r.reason ?? ''] ?? 'This order cannot be reviewed.'}</p><a class="btn btn-o" href="/orders/{o.id}">Back to the order</a></div>
	{:else if !admin}
		<div class="card rq-empty"><h2>Ask an admin</h2><p>Only an owner or admin can write a review.</p></div>
	{:else if published && !editing}
		<section class="card od-card"><div class="row" style="justify-content:space-between;flex-wrap:wrap"><h2>{rv?.title}</h2><span class="od-chip n">Published {longDate(rv?.published_at)}</span></div>
			<p style="white-space:pre-wrap;overflow-wrap:anywhere">{rv?.body}</p>
			<dl class="od-facts">{#each RATINGS as [k, l] (k)}<div><dt>{l}</dt><dd>{rv?.[k]} of 5</dd></div>{/each}<div><dt>Would order again</dt><dd>{rv?.would_order_again}</dd></div></dl>
			{#if r.can_edit}<p class="od-note">You can edit this for {Math.floor(left / 3_600_000)} more hours.</p><div><Button variant="outline" onclick={start}>Edit review</Button></div>{:else}<p class="od-note">The 24 hour edit time ended.</p>{/if}
		</section>
	{:else}
		<div class="rq-wiz">
			<div>
				<ol class="rq-steps" aria-label="Steps">{#each STEPS as s, i (s)}<li class:on={i === step} class:done={i < step}><button type="button" disabled={i >= step} onclick={() => go(i)}><i>{i + 1}</i>{s}</button>{#if i < STEPS.length - 1}<span class="ln"></span>{/if}</li>{/each}</ol>
				<div class="rq-progress" role="progressbar" aria-label="Step {step + 1} of 3" aria-valuenow={step + 1} aria-valuemin="1" aria-valuemax="3"><i style="width:{(step + 1) * 33.3}%"></i></div>
				<form class="rq-step rq-in" onsubmit={(e) => { e.preventDefault(); if (step < 2) void next(); }} novalidate>
					<h2 tabindex="-1" bind:this={heading}>{STEPS[step]}</h2>
					{#if act.error && !act.code?.startsWith('REVIEW_CONTACT')}<Alert variant="error">{act.error}</Alert>{/if}
					{#if step === 0}
						{#each RATINGS as [k, l, hint] (k)}
							<fieldset class="od-stars-row" style="border:0;padding:0;margin:0"><legend class="lbl">{l} <small class="od-note" style="font-weight:400">{hint}</small></legend>
								<div class="od-stars" role="radiogroup" aria-label={l}>{#each [1, 2, 3, 4, 5] as n (n)}<label class:on={n <= vals[k]}><input type="radio" name={k} value={n} checked={vals[k] === n} onchange={() => (vals[k] = n)} /><Star size={26} weight={n <= vals[k] ? 'fill' : 'regular'} aria-hidden="true" /><span class="sr">{n} of 5</span></label>{/each}</div>
								{#if errors[k]}<p class="err">{errors[k]}</p>{/if}
							</fieldset>
						{/each}
						<fieldset class="od-choice"><legend>Would you order from this store again?</legend>
							{#each [['yes', 'Yes'], ['maybe', 'Maybe'], ['no', 'No']] as [v, l] (v)}<label><input type="radio" bind:group={again} value={v} /><span>{l}</span></label>{/each}
						</fieldset>
						{#if errors.would_order_again}<p class="err">{errors.would_order_again}</p>{/if}
					{:else if step === 1}
						<Field label="Title" error={errors.title} count={[title.trim().length, 80]}>{#snippet children({ id, invalid })}<div class="inp" class:bad={invalid}><input {id} bind:value={title} maxlength="80" autocomplete="off" /></div>{/snippet}</Field>
						<Field label="Your review" hint="Do not add phone numbers, emails or links." error={errors.body} count={[body.trim().length, 2000]}>{#snippet children({ id, invalid })}<div class="inp ta" class:bad={invalid}><textarea {id} rows="7" maxlength="2000" bind:value={body}></textarea></div>{/snippet}</Field>
						{#if photos.length}<ul class="rq-files">{#each photos as p (p.token)}<li><span class="name">{p.name}</span><button type="button" class="linkbtn" onclick={() => (photos = photos.filter((x) => x !== p))}>Remove</button></li>{/each}</ul>{/if}
						{#if photos.length < 4}<FileDrop purpose="review_photo" label="Photos (optional, up to 4)" accept=".jpg,.jpeg,.png" maxMb={5} bind:token={ptoken} bind:name={pname} onchange={addPhoto} />{/if}
					{:else}
						<fieldset class="od-choice"><legend>Show my name as</legend>
							<label><input type="radio" bind:group={showName} value={true} /><span>{o.my_side === 'buyer' ? 'My company name' : 'Company name'}</span></label>
							<label><input type="radio" bind:group={showName} value={false} /><span>Verified buyer</span></label>
						</fieldset>
						<p class="od-note">Your review is public on the store page. You can edit it for 24 hours.</p>
					{/if}
					<div class="rq-actions">
						<span class="row g8">{#if step > 0}<Button variant="outline" onclick={() => go(step - 1)} disabled={act.busy}>Back</Button>{/if}{#if step < 2 && !editing}<Button variant="text" onclick={() => void saveDraft()} disabled={act.busy}>Save as draft</Button>{/if}</span>
						{#if step < 2}<Button type="submit" loading={act.busy}>Next</Button>{:else}<Button onclick={() => { pub.reset(); sure = true; }}>{editing ? 'Save changes' : 'Publish review'}</Button>{/if}
					</div>
				</form>
			</div>
			<aside class="rq-sum">
				<section class="card od-card"><h3>Preview</h3>
					<p>{#each [1, 2, 3, 4, 5] as n (n)}<Star size={16} weight={n <= Math.round((vals.quality + vals.as_described + vals.communication + vals.shipping_time) / 4) ? 'fill' : 'regular'} aria-hidden="true" />{/each}</p>
					<b>{title || 'Your title'}</b><p class="od-note" style="white-space:pre-wrap;overflow-wrap:anywhere">{body || 'Your review shows here.'}</p><small class="od-note">{showName ? 'Company name' : 'Verified buyer'}</small></section>
				<section class="card od-card tint"><h3>Review guidelines</h3><ul class="plain"><li>Say what happened, not what you feel.</li><li>No phone numbers, emails or links.</li><li>One review for each order.</li></ul></section>
			</aside>
		</div>
	{/if}
</div></div>

<ConfirmDialog bind:open={sure} title={editing ? 'Save your changes?' : 'Publish your review?'} text="Your review is public on the store page." confirm={editing ? 'Save changes' : 'Publish'} busy={pub.busy} error={pub.error} onconfirm={() => void publish()} />
