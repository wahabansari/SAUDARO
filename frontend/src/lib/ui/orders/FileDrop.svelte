<script lang="ts">
	import UploadSimple from 'phosphor-svelte/lib/UploadSimple';
	import CheckCircle from 'phosphor-svelte/lib/CheckCircle';
	import X from 'phosphor-svelte/lib/X';
	import { upload, ApiFail } from '$lib/rfq/client';
	import { explain } from '$lib/orders/act.svelte';

	interface Props {
		purpose: 'proof' | 'document' | 'evidence' | 'refund' | 'review_photo';
		label: string;
		/** The token of the staged file. The form sends this, never the file. */
		token?: string | null;
		name?: string | null;
		accept?: string;
		maxMb?: number;
		error?: string | null;
		onchange?: () => void;
	}
	let { purpose, label, token = $bindable(null), name = $bindable(null), accept = '.pdf,.jpg,.jpeg,.png', maxMb = 10, error = null, onchange }: Props = $props();
	let phase = $state<'idle' | 'sending' | 'done' | 'failed'>('idle');
	let problem = $state<string | null>(null);
	let over = $state(false);
	let input = $state<HTMLInputElement>();
	const id = $props.id();
	const shown = $derived(problem ?? error);
	const allowed = $derived(accept.split(',').map((a) => a.trim().toLowerCase()));

	async function pick(file: File | undefined) {
		if (!file) return;
		problem = null;
		const ext = '.' + (file.name.split('.').pop() ?? '').toLowerCase();
		if (!allowed.includes(ext)) {
			problem = `Use one of ${allowed.join(', ').replace(/\./g, '').toUpperCase()}.`;
			phase = 'failed';
			return;
		}
		if (file.size > maxMb * 1_000_000) {
			problem = `This file is larger than ${maxMb} MB.`;
			phase = 'failed';
			return;
		}
		phase = 'sending';
		try {
			const r = await upload<{ file_token: string; name: string }>(`uploads?purpose=${purpose}`, file);
			token = r.file_token;
			name = r.name;
			phase = 'done';
			onchange?.();
		} catch (e) {
			problem = e instanceof ApiFail && e.code === 'AUTH_SESSION_ENDED' ? 'Sign in again to continue, then add the file again.' : explain(e);
			phase = 'failed';
		}
	}
	function clear() {
		token = null;
		name = null;
		phase = 'idle';
		problem = null;
		if (input) input.value = '';
		onchange?.();
	}
</script>

<div class="od-file">
	<span class="lbl" id="{id}-l">{label}</span>
	{#if phase === 'done' && name}
		<div class="od-chipf"><CheckCircle size={18} weight="fill" class="ok" aria-hidden="true" /><span class="name">{name}</span><button type="button" class="linkbtn" onclick={clear} aria-label="Remove {name}"><X size={16} aria-hidden="true" weight="duotone" /></button></div>
	{:else}
		<div
			class="od-drop"
			class:over
			role="button"
			tabindex="0"
			aria-labelledby="{id}-l"
			aria-describedby={shown ? `${id}-e` : undefined}
			onclick={() => input?.click()}
			onkeydown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), input?.click())}
			ondragover={(e) => { e.preventDefault(); over = true; }}
			ondragleave={() => (over = false)}
			ondrop={(e) => { e.preventDefault(); over = false; void pick(e.dataTransfer?.files[0]); }}
		>
			{#if phase === 'sending'}
				<div role="progressbar" aria-label="Uploading" class="od-bar" style="margin:8px 0"><i style="animation:rq-sk 1.2s linear infinite"></i></div>Uploading…
			{:else}
				<UploadSimple size={22} aria-hidden="true" weight="duotone" /><div>Drop a file or <u>choose one</u></div><small>{allowed.join(' ').replace(/\./g, '').toUpperCase()}, up to {maxMb} MB</small>
			{/if}
		</div>
		<input bind:this={input} type="file" {accept} hidden onchange={(e) => void pick(e.currentTarget.files?.[0])} />
	{/if}
	<div aria-live="polite">{#if shown}<p class="err" id="{id}-e">{shown}</p>{/if}</div>
</div>
