<script lang="ts">
	import Meta from '$lib/ui/market/Meta.svelte';
	import CopyField from '$lib/ui/m5/CopyField.svelte';
	import Field from '$lib/ui/rfq/FormField.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import { Act } from '$lib/orders/act.svelte';
	import { SOURCES } from '$lib/m5/format';
	import { untrack } from 'svelte';

	let { data } = $props();
	const s = $derived(data.share);
	const act = new Act();
	let title = $state(untrack(() => data.share?.share_title ?? ''));
	let text = $state(untrack(() => data.share?.share_text ?? ''));
	let btnText = $state(untrack(() => data.share?.button_text ?? 'Request a quote'));
	let btnColor = $state<'brand' | 'dark' | 'light'>(untrack(() => data.share?.button_color ?? 'brand'));
	async function save() {
		await act.run('PUT', 'stores/me/share', { share_title: title.trim() || null, share_text: text.trim() || null, button_text: btnText.trim(), button_color: btnColor }, 'Saved');
	}
	const snippet = $derived(s ? `<a href="${s.links.url}" style="display:inline-block;padding:10px 20px;border-radius:99px;text-decoration:none;font-weight:600;font-family:sans-serif;${btnColor === 'brand' ? 'background:#1f4c9e;color:#fff' : btnColor === 'dark' ? 'background:#111827;color:#fff' : 'background:#fff;color:#111827;border:1px solid #111827'}">${btnText.replace(/[<>&"]/g, '')}</a>` : '');
	const max = $derived(Math.max(1, ...(data.stats?.by_day.map((d) => d.views) ?? [1])));
	const links = $derived(s ? [['WhatsApp', s.links.whatsapp], ['LinkedIn', s.links.linkedin], ['Email', s.links.email], ['Facebook', s.links.facebook]] : []);
</script>

<Meta title="Share your store" description="Links, QR code and a quote button for your store." noindex />
<div class="rq-page od-page"><div class="wrap">
	<div class="ph">
	<nav class="crumb" aria-label="Breadcrumb"><a href="/">Home</a><span aria-hidden="true">›</span><a href="/sell">Seller area</a><span aria-hidden="true">›</span><b>Share</b></nav>
	<div class="od-head"><div><h1>Share your store</h1><p>Send buyers straight to your store. We count visits from each link.</p></div></div>
	</div>

	{#if data.state !== 'ok' || !s}
		<div class="card rq-empty">
			{#if data.state === 'buyer'}
				<h2>Your company does not have a store</h2>
				<p>Store links are for exporters and manufacturers. As a buyer you can invite other companies instead.</p>
				<a class="btn btn-p" href="/seller/invite">Invite companies</a>
			{:else}
				<h2>{data.state === 'none' ? 'Open your store first' : 'Your store is not live yet'}</h2>
				<p>{data.state === 'none' ? 'Create your store, then come back to share it.' : 'Publish your store and your links will appear here.'}</p>
				<a class="btn btn-p" href="/sell/store">Go to store settings</a>
			{/if}
		</div>
	{:else}
		<div class="sh-grid">
			<section class="card od-card"><h2>Your store link</h2>
				<CopyField label="Store link" value={s.links.url} />
				<div class="row g8" style="flex-wrap:wrap">{#each links as [label, href] (label)}<a class="btn btn-o btn-sm" {href} target="_blank" rel="noopener noreferrer">{label}</a>{/each}</div>
			</section>
			<section class="card od-card"><h2>QR code</h2>
				<img class="sh-qr" src="/api/v1/stores/me/share/qr.svg" alt="QR code that opens {s.store_name}" width="200" height="200" />
				<div class="row g8"><a class="btn btn-o btn-sm" href="/api/v1/stores/me/share/qr.svg" download="store-qr.svg">Download SVG</a><a class="btn btn-o btn-sm" href="/api/v1/stores/me/share/qr.png" download="store-qr.png">Download PNG</a></div>
			</section>
			<section class="card od-card" style="grid-column:1/-1"><h2>Card and button</h2>
				{#if act.error}<div role="alert"><Alert variant="error">{act.error}</Alert></div>{/if}
				<div class="iv-grid2">
					<Field label="Card title" optional count={[title.length, 80]} error={act.fields.share_title}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={title} maxlength="80" dir="auto" /></div>{/snippet}</Field>
					<Field label="Button text" error={act.fields.button_text}>{#snippet children({ id })}<div class="inp"><input {id} bind:value={btnText} maxlength="30" dir="auto" /></div>{/snippet}</Field>
				</div>
				<Field label="Card text" optional count={[text.length, 200]} error={act.fields.share_text}>{#snippet children({ id })}<div class="inp ta"><textarea {id} bind:value={text} maxlength="200" rows="2" dir="auto"></textarea></div>{/snippet}</Field>
				<fieldset style="border:0;padding:0;margin:0"><legend class="lbl">Button style</legend>
					<div class="row g8">{#each [['brand', 'Blue'], ['dark', 'Dark'], ['light', 'Light']] as [v, l] (v)}<label class="iv-opt"><input type="radio" name="bc" value={v} bind:group={btnColor} /><span>{l}</span></label>{/each}</div>
				</fieldset>
				<div><span class="lbl">Preview</span><br /><span class="sh-btn {btnColor}">{btnText || 'Request a quote'}</span></div>
				<CopyField label="Button code for your own website" value={snippet} multiline />
				<div><button class="btn btn-p" type="button" disabled={act.busy || btnText.trim().length < 2} onclick={save}>{act.busy ? 'Saving…' : 'Save'}</button></div>
			</section>
			<section class="card od-card" style="grid-column:1/-1"><h2>Visits</h2>
				<div class="row g8" role="group" aria-label="Period">{#each [7, 30, 90] as d (d)}<a class="btn btn-sm {data.days === d ? 'btn-p' : 'btn-o'}" href="?days={d}" aria-current={data.days === d ? 'true' : undefined}>{d} days</a>{/each}</div>
				{#if !data.stats?.total}
					<p>No visits yet. Share your link to see them here.</p>
				{:else}
					<div class="sh-stats"><div class="iv-tile"><small>Visits</small><b>{data.stats.total}</b></div>{#each data.stats.by_source.slice(0, 3) as src (src.source)}<div class="iv-tile"><small>{SOURCES[src.source] ?? src.source}</small><b>{src.views}</b></div>{/each}</div>
					<div role="img" aria-label="Visits per day, {data.stats.total} in total" style="display:flex;align-items:flex-end;gap:2px;height:90px">
						{#each data.stats.by_day as d (d.day)}<div title="{d.day}: {d.views}" style="flex:1;min-width:2px;background:var(--brand);border-radius:2px 2px 0 0;height:{Math.max(3, (d.views / max) * 100)}%"></div>{/each}
					</div>
					<table class="im-table"><caption class="sr-only">Visits by source</caption><thead><tr><th>Source</th><th>Visits</th></tr></thead><tbody>{#each data.stats.by_source as r (r.source)}<tr><td>{SOURCES[r.source] ?? r.source}</td><td class="od-num">{r.views}</td></tr>{/each}</tbody></table>
				{/if}
			</section>
		</div>
	{/if}
</div></div>
