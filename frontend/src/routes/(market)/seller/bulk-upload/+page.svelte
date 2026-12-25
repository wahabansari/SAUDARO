<script lang="ts">
	import { goto, invalidateAll } from '$app/navigation';
	import { onDestroy } from 'svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	import Alert from '$lib/ui/Alert.svelte';
	import Chip from '$lib/ui/m5/Chip.svelte';
	import ConfirmDialog from '$lib/ui/orders/ConfirmDialog.svelte';
	import { Act, explain } from '$lib/orders/act.svelte';
	import { upload, call } from '$lib/rfq/client';
	import { toasts } from '$lib/market/state.svelte';
	import { dateTime } from '$lib/orders/format';
	import { IMPORT_STATUS, IMPORT_COLUMNS } from '$lib/m5/format';
	import type { ImportRow } from '$lib/m5/types';

	let { data } = $props();
	const job = $derived(data.job);
	let over = $state(false);
	let sending = $state(false);
	let problem = $state<string | null>(null);
	let picker = $state<HTMLInputElement>();

	async function pick(file: File | undefined) {
		if (!file) return;
		problem = null;
		if (!/\.(xlsx|csv)$/i.test(file.name)) { problem = 'Use the template: an .xlsx or .csv file.'; return; }
		if (file.size > 5 * 1024 * 1024) { problem = 'The file is over 5 MB. Split it into smaller files.'; return; }
		sending = true;
		try {
			const j = await upload<{ id: string }>('product-imports', file);
			await goto(`?job=${j.id}`, { invalidateAll: true });
		} catch (e) { problem = explain(e); } finally { sending = false; if (picker) picker.value = ''; }
	}

	// A job still being read is checked again every 2 seconds, and never while the tab is hidden.
	let timer: ReturnType<typeof setInterval> | undefined;
	$effect(() => {
		clearInterval(timer);
		if (job && ['queued', 'parsing'].includes(job.status)) timer = setInterval(() => { if (!document.hidden) void invalidateAll(); }, 2000);
		return () => clearInterval(timer);
	});
	onDestroy(() => clearInterval(timer));

	let editing = $state<{ row: number; col: string } | null>(null);
	let draft = $state('');
	let rowError = $state<Record<number, string>>({});
	function edit(r: ImportRow, col: string) { editing = { row: r.row_no, col }; draft = (r.values?.[col] ?? r.raw?.[col] ?? '') as string; }
	async function commit(r: ImportRow) {
		if (!editing || !job) return;
		const { col } = editing;
		editing = null;
		if (draft === (r.values?.[col] ?? '')) return;
		try {
			await call('PATCH', `product-imports/${job.id}/rows/${r.row_no}`, { [col]: draft });
			delete rowError[r.row_no];
			await invalidateAll();
		} catch (e) { rowError[r.row_no] = explain(e); }
	}
	async function skip(r: ImportRow) {
		if (!job) return;
		try { await call('POST', `product-imports/${job.id}/rows/${r.row_no}/skip`); await invalidateAll(); } catch (e) { rowError[r.row_no] = explain(e); }
	}
	const pub = new Act();
	let dPub = $state(false);
	let onlyOk = $state(true);
	async function publish() {
		if (!job) return;
		const out = await pub.run<{ created: number; needs_pictures: number }>('POST', `product-imports/${job.id}/publish`, { only_ok: onlyOk });
		if (out) { dPub = false; toasts.push(`${out.created} products added as drafts`); }
	}
	const cols = IMPORT_COLUMNS;
	const done = $derived(job?.status === 'published');
</script>

<Meta title="Bulk upload" description="Add many products from a spreadsheet." noindex />
<div class="rq-page od-page"><div class="wrap">
	<div class="ph">
	<nav class="crumb" aria-label="Breadcrumb"><a href="/">Home</a><span aria-hidden="true">›</span><a href="/sell">Seller area</a><span aria-hidden="true">›</span><b>Bulk upload</b></nav>
	<div class="od-head"><div><h1>Bulk upload</h1><p>Add many products from a spreadsheet. They are saved as drafts, so you can add pictures before anything goes live.</p></div></div>
	</div>

	{#if !job}
		<div class="card od-card">
			<h2>1. Get the template</h2>
			<div class="row g8"><a class="btn btn-o" href="/api/v1/product-imports/template.xlsx" download>Excel template</a><a class="btn btn-o" href="/api/v1/product-imports/template.csv" download>CSV template</a></div>
			<h2>2. Upload your file</h2>
			{#if problem}<div role="alert"><Alert variant="error">{problem}</Alert></div>{/if}
			<div class="drop" class:over role="group" aria-label="Upload a spreadsheet" ondragover={(e) => { e.preventDefault(); over = true; }} ondragleave={() => (over = false)} ondrop={(e) => { e.preventDefault(); over = false; void pick(e.dataTransfer?.files[0]); }} style="border:2px dashed var(--line2);border-radius:var(--r-lg);padding:28px;text-align:center;{over ? 'border-color:var(--brand)' : ''}">
				<p>Drop your .xlsx or .csv here (up to 5 MB, 200 rows)</p>
				<button type="button" class="btn btn-p" disabled={sending} onclick={() => picker?.click()}>{sending ? 'Reading your file…' : 'Choose file'}</button>
				<input bind:this={picker} type="file" accept=".xlsx,.csv" hidden onchange={(e) => void pick(e.currentTarget.files?.[0])} />
			</div>
		</div>
		{#if data.jobs.length}
			<h2 style="margin:24px 0 12px;font-size:18px">Earlier uploads</h2>
			<ul class="iv-rows">{#each data.jobs as j (j.id)}
				<li><a class="iv-row" href="?job={j.id}" style="grid-template-columns:1.5fr 1fr 1fr auto"><span><b dir="auto">{j.original_name}</b><small>{dateTime(j.created_at)}</small></span><span>{j.total_rows} rows</span><span>{j.error_rows} with problems</span><Chip status={j.status} table={IMPORT_STATUS} /></a></li>
			{/each}</ul>
		{/if}
	{:else}
		<div class="card od-card">
			<div class="row" style="justify-content:space-between;gap:12px;flex-wrap:wrap">
				<div><h2 dir="auto">{job.original_name}</h2><p class="od-note">{dateTime(job.created_at)}</p></div>
				<Chip status={job.status} table={IMPORT_STATUS} />
			</div>
			{#if ['queued', 'parsing'].includes(job.status)}<p role="status">Reading your file…</p>
			{:else if job.status === 'failed'}<Alert variant="error">{job.fail_reason ?? 'We could not read this file.'} Download the template and try again.</Alert>
			{:else}
				<div class="sh-stats"><div class="iv-tile"><small>Rows</small><b>{job.total_rows}</b></div><div class="iv-tile"><small>Ready</small><b>{job.ok_rows}</b></div><div class="iv-tile"><small>Need a fix</small><b>{job.error_rows}</b></div><div class="iv-tile"><small>Added</small><b>{job.published_rows}</b></div></div>
				{#if done}
					<div class="od-banner info">Done. {job.published_rows} products were added as drafts. <a href="/sell/products">Add pictures and publish them</a></div>
				{:else}
					<div class="row g8" style="flex-wrap:wrap">
						<button class="btn btn-p" type="button" disabled={job.ok_rows === 0} onclick={() => { onlyOk = true; pub.reset(); dPub = true; }}>Add {job.ok_rows} ready products</button>
						{#if job.error_rows}<a class="btn btn-o" href="/api/v1/product-imports/{job.id}/errors.csv" download>Download problem list</a>
							<a class="btn btn-o" href={data.filter ? `?job=${job.id}` : `?job=${job.id}&rows=errors`}>{data.filter ? 'Show all rows' : 'Show only problems'}</a>{/if}
					</div>
				{/if}
				<div style="overflow-x:auto"><table class="im-table">
					<caption class="sr-only">Rows of your upload. Select a cell to correct it.</caption>
					<thead><tr><th>Row</th>{#each cols as [k, label] (k)}<th>{label}</th>{/each}<th><span class="sr-only">Actions</span></th></tr></thead>
					<tbody>
						{#each data.rows as r (r.row_no)}
							<tr class:bad={r.status === 'error'}>
								<td class="od-num">{r.row_no}{#if r.status === 'skipped'}<br /><small>skipped</small>{/if}</td>
								{#each cols as [k, label] (k)}
									<td>
										{#if editing?.row === r.row_no && editing.col === k}
											<!-- svelte-ignore a11y_autofocus -->
											<input aria-label="{label}, row {r.row_no}" bind:value={draft} onblur={() => commit(r)} onkeydown={(e) => { if (e.key === 'Enter') e.currentTarget.blur(); if (e.key === 'Escape') editing = null; }} autofocus />
										{:else}
											<button type="button" class="cell" disabled={done || r.status === 'published' || r.status === 'skipped'} onclick={() => edit(r, k)} aria-label="Edit {label}, row {r.row_no}"><span dir="auto">{r.values?.[k] ?? r.raw?.[k] ?? ''}</span></button>
										{/if}
										{#if r.errors?.[k]}<span class="msg">{r.errors[k]}</span>{/if}
									</td>
								{/each}
								<td>{#if !done && r.status !== 'skipped' && r.status !== 'published'}<button class="btn btn-t btn-sm" type="button" onclick={() => skip(r)}>Skip</button>{/if}{#if rowError[r.row_no]}<span class="msg">{rowError[r.row_no]}</span>{/if}</td>
							</tr>
						{/each}
					</tbody>
				</table></div>
				{#if data.more}<p class="od-note">Showing the first 100 rows. Fix these, and the next ones will follow.</p>{/if}
			{/if}
			<div><a class="btn btn-t" href="/seller/bulk-upload">Upload another file</a></div>
		</div>
	{/if}
</div></div>

<ConfirmDialog bind:open={dPub} title="Add products" text="The products are saved as drafts, so nothing goes live. You can add pictures and publish them one by one." confirm="Add products" busy={pub.busy} error={pub.error} requestId={pub.requestId} onconfirm={publish} />
