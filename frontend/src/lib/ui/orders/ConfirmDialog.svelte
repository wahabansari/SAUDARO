<script lang="ts">
	import type { Snippet } from 'svelte';
	import Dialog from '$lib/ui/rfq/Dialog.svelte';
	import Button from '$lib/ui/Button.svelte';
	import Alert from '$lib/ui/Alert.svelte';

	interface Props {
		open: boolean; title: string; text?: string; confirm: string; cancel?: string; busy?: boolean; error?: string | null;
		danger?: boolean; disabled?: boolean; requestId?: string | null; onconfirm: () => void; children?: Snippet;
	}
	let { open = $bindable(), title, text, confirm, cancel = 'Cancel', busy = false, error = null, danger = false, disabled = false, requestId = null, onconfirm, children }: Props = $props();
</script>

<Dialog bind:open {title} {busy}>
	<form onsubmit={(e) => { e.preventDefault(); if (!busy && !disabled) onconfirm(); }}>
		<div class="body">
			{#if error}<Alert variant="error">{error}{#if requestId}<br /><small>Error code: <span class="od-mono">{requestId}</span></small>{/if}</Alert>{/if}
			{#if text}<p>{text}</p>{/if}
			{@render children?.()}
		</div>
		<footer>
			<Button variant="outline" onclick={() => (open = false)} disabled={busy}>{cancel}</Button>
			<Button type="submit" loading={busy} {disabled}><span class:bad={danger}>{confirm}</span></Button>
		</footer>
	</form>
</Dialog>
