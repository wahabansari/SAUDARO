<script lang="ts">
	import { onMount } from 'svelte';
	import CheckCircle from 'phosphor-svelte/lib/CheckCircle';
	import Alert from '$lib/ui/Alert.svelte';
	import Button from '$lib/ui/Button.svelte';
	import { OFFLINE, readFail, waitText, type ApiFail } from '$lib/m6/api';
	import { fileProblem, ticketSchema, TOPICS } from '$lib/schemas/m6';

	interface Props { prefill: { topic: string; ref: string; error: string }; replyText: string | null; signedIn: boolean }
	let { prefill, replyText }: Props = $props();

	interface Attached { key: string; name: string; size: number; state: 'up' | 'ok' | 'bad'; id?: string; msg?: string }
	let name = $state('');
	let email = $state('');
	let topic = $state('');
	let linkedRef = $state('');
	let message = $state('');
	let website = $state('');
	let files = $state<Attached[]>([]);
	let errors = $state<Record<string, string>>({});
	let banner = $state<string | null>(null);
	let busy = $state(false);
	let over = $state(false);
	let done = $state<string | null>(null);
	let copied = $state<'yes' | 'no' | null>(null);
	let startedAt = 0;
	let idem = '';
	let summary: HTMLElement | undefined = $state();
	let picker: HTMLInputElement | undefined = $state();

	onMount(() => {
		startedAt = Date.now();
		idem = crypto.randomUUID();
		topic = prefill.topic;
		linkedRef = prefill.ref;
	});
	const uploading = $derived(files.some((f) => f.state === 'up'));
	const total = $derived(files.reduce((n, f) => n + f.size, 0));

	async function add(list: FileList | null) {
		for (const f of Array.from(list ?? [])) {
			const key = crypto.randomUUID();
			const bad = fileProblem(f, files.length, total);
			if (bad) { files = [...files, { key, name: f.name, size: f.size, state: 'bad', msg: bad }]; continue; }
			files = [...files, { key, name: f.name, size: f.size, state: 'up' }];
			const fd = new FormData();
			fd.set('file', f);
			try {
				const res = await fetch('/api/v1/public/support/attachments', { method: 'POST', headers: { origin: location.origin }, body: fd });
				if (!res.ok) { const e = await readFail(res); patch(key, { state: 'bad', msg: e.message }); continue; }
				const body = (await res.json()) as { id: string };
				patch(key, { state: 'ok', id: body.id });
			} catch {
				patch(key, { state: 'bad', msg: OFFLINE.message });
			}
		}
		if (picker) picker.value = '';
	}
	const patch = (key: string, p: Partial<Attached>) => (files = files.map((f) => (f.key === key ? { ...f, ...p } : f)));
	const remove = (key: string) => (files = files.filter((f) => f.key !== key));
	const kb = (n: number) => (n >= 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);

	async function submit(e: SubmitEvent) {
		e.preventDefault();
		banner = null;
		const parsed = ticketSchema.safeParse({ name, email, topic, linked_ref: linkedRef, message });
		if (!parsed.success) {
			errors = Object.fromEntries(parsed.error.issues.map((i) => [String(i.path[0]), i.message]));
			queueMicrotask(() => summary?.focus());
			return;
		}
		errors = {};
		busy = true;
		const d = parsed.data;
		try {
			const res = await fetch('/api/v1/public/support/tickets', {
				method: 'POST',
				headers: { origin: location.origin, 'content-type': 'application/json', 'idempotency-key': idem },
				body: JSON.stringify({
					name: d.name, email: d.email, topic: d.topic, message: d.message,
					...(d.linked_ref ? { linked_ref: d.linked_ref } : {}),
					...(prefill.error ? { error_ref: prefill.error } : {}),
					attachment_ids: files.filter((f) => f.state === 'ok' && f.id).map((f) => f.id),
					website, form_started_at: startedAt
				})
			});
			if (res.ok) { done = ((await res.json()) as { ref: string }).ref; return; }
			fail(await readFail(res));
		} catch {
			fail(OFFLINE);
		} finally {
			busy = false;
		}
	}
	function fail(f: ApiFail) {
		const map: Record<string, string> = {};
		for (const [k, v] of Object.entries(f.fields)) map[k === 'linked_ref' ? 'linked_ref' : k] = v;
		errors = map;
		if (f.code === 'RATE_LIMITED' || f.code === 'AUTH_RATE_LIMITED' || f.status === 429) banner = `${waitText(f)} Or use WhatsApp.`;
		else if (f.code === 'ATTACHMENT_LIMIT') banner = 'You can add up to 5 files and 25 MB.';
		else if (Object.keys(map).length === 0 || f.status >= 500) banner = f.requestId ? `${f.message} Reference: ${f.requestId}` : f.message;
		else banner = 'Please fix the highlighted fields.';
		queueMicrotask(() => summary?.focus());
	}
	async function copy() {
		try { await navigator.clipboard.writeText(done ?? ''); copied = 'yes'; } catch { copied = 'no'; }
	}
</script>

{#if done}
	<div class="card m6-form bar-in" role="status">
		<CheckCircle size={36} weight="duotone" color="var(--ok)" aria-hidden="true" />
		<h2>We received your message</h2>
		<p>Your reference:</p>
		<div class="m6-ref"><span>{done}</span><Button variant="outline" size="sm" onclick={copy}>Copy</Button></div>
		{#if copied === 'yes'}<p class="note">Copied.</p>{:else if copied === 'no'}<p class="note">Copy is blocked here. Select the reference above.</p>{/if}
		<p>{replyText ?? 'We will reply by email.'}</p>
		<p class="note">If the address is valid, a confirmation email is on its way.</p>
	</div>
{:else}
	<form class="card m6-form" onsubmit={submit} novalidate>
		<h2 style="font-size:20px">Send us a message</h2>
		<div bind:this={summary} tabindex="-1" aria-live="polite">
			{#if banner}<Alert variant="error">{banner}</Alert>{/if}
			{#if Object.keys(errors).length}
				<Alert variant="error"><ul style="padding-left:18px">{#each Object.entries(errors) as [k, v] (k)}<li><a href="#sf-{k}">{v}</a></li>{/each}</ul></Alert>
			{/if}
		</div>
		<div class="m6-f"><label for="sf-name">Your name</label><input id="sf-name" class="m6-in" class:bad={errors.name} bind:value={name} autocomplete="name" dir="auto" maxlength="80" aria-invalid={!!errors.name} aria-describedby={errors.name ? 'sf-name-e' : undefined} />{#if errors.name}<span id="sf-name-e" class="err">{errors.name}</span>{/if}</div>
		<div class="m6-f"><label for="sf-email">Email</label><input id="sf-email" type="email" class="m6-in" class:bad={errors.email} bind:value={email} autocomplete="email" maxlength="254" aria-invalid={!!errors.email} aria-describedby={errors.email ? 'sf-email-e' : undefined} />{#if errors.email}<span id="sf-email-e" class="err">{errors.email}</span>{/if}</div>
		<div class="m6-f"><label for="sf-topic">Topic</label><select id="sf-topic" class="m6-in" class:bad={errors.topic} bind:value={topic}><option value="">Choose a topic</option>{#each TOPICS as [v, l] (v)}<option value={v}>{l}</option>{/each}</select>{#if errors.topic}<span id="sf-topic-e" class="err">{errors.topic}</span>{/if}</div>
		<div class="m6-f"><label for="sf-linked_ref">Order or RFQ number <span class="note">(optional)</span></label><input id="sf-linked_ref" class="m6-in" class:bad={errors.linked_ref} bind:value={linkedRef} maxlength="40" />{#if errors.linked_ref}<span class="err">{errors.linked_ref}</span>{/if}</div>
		<div class="m6-f"><label for="sf-message">Message</label><textarea id="sf-message" class="m6-in" class:bad={errors.message} bind:value={message} maxlength="4000" dir="auto" aria-describedby="sf-msg-h"></textarea>
			<span id="sf-msg-h" class="hint">Do not send passwords or full card numbers.{#if message.length > 3500} {message.length}/4000{/if}</span>{#if errors.message}<span class="err">{errors.message}</span>{/if}</div>

		<div class="m6-f">
			<span id="fd-l" style="font-weight:600;font-size:14px">Attachments <span class="note">(optional)</span></span>
			<div class="m6-drop" class:over role="group" aria-labelledby="fd-l"
				ondragover={(e) => { e.preventDefault(); over = true; }} ondragleave={() => (over = false)}
				ondrop={(e) => { e.preventDefault(); over = false; void add(e.dataTransfer?.files ?? null); }}>
				<p class="note">Drop files here, or</p>
				<Button variant="outline" size="sm" onclick={() => picker?.click()}>Choose files</Button>
				<input bind:this={picker} type="file" multiple hidden accept=".pdf,.png,.jpg,.jpeg,.webp,.docx,.xlsx,.txt,.csv" onchange={(e) => add(e.currentTarget.files)} />
				<p class="note" style="margin-top:6px">Up to 5 files, 10 MB each, 25 MB together. PDF, PNG, JPEG, WebP, DOCX, XLSX, TXT, CSV.</p>
			</div>
			{#if files.length}
				<ul class="m6-files">
					{#each files as f (f.key)}
						<li>
							<span style="min-width:0;overflow-wrap:anywhere">{f.name} <span class="note">{kb(f.size)}</span>{#if f.msg}<br /><span class="err">{f.msg}</span>{/if}</span>
							<span style="display:flex;gap:8px;align-items:center">
								{#if f.state === 'up'}<progress aria-label="Uploading {f.name}"></progress>{/if}
								<button type="button" class="btn btn-t btn-sm" onclick={() => remove(f.key)} aria-label="Remove {f.name}">Remove</button>
							</span>
						</li>
					{/each}
				</ul>
			{/if}
		</div>

		<div class="m6-hp" aria-hidden="true"><label for="sf-web">Website</label><input id="sf-web" name="website" tabindex="-1" autocomplete="off" bind:value={website} /></div>
		<Button type="submit" loading={busy} disabled={uploading}>Send message</Button>
	</form>
{/if}
