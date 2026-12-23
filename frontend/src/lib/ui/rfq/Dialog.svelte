<script lang="ts">
	import type { Snippet } from 'svelte';
	import X from 'phosphor-svelte/lib/X';

	interface Props {
		open: boolean;
		title: string;
		busy?: boolean;
		wide?: boolean;
		onclose?: () => void;
		children: Snippet;
	}
	let { open = $bindable(), title, busy = false, wide = false, onclose, children }: Props = $props();
	let el = $state<HTMLDialogElement>();
	const id = $props.id();

	$effect(() => {
		if (!el) return;
		if (open && !el.open) el.showModal();
		if (!open && el.open) el.close();
	});
	function close() {
		if (busy) return; // while a request runs, nothing closes the dialog
		open = false;
		onclose?.();
	}
</script>

<dialog bind:this={el} class="rq-dlg" class:wide aria-labelledby="{id}-t" oncancel={(e) => { e.preventDefault(); close(); }} onclick={(e) => { if (e.target === el) close(); }}>
	{#if open}
		<div class="rq-dlg-in">
			<header>
				<h2 id="{id}-t">{title}</h2>
				<button type="button" class="mx" aria-label="Close" disabled={busy} onclick={close}><X size={18} aria-hidden="true" /></button>
			</header>
			{@render children()}
		</div>
	{/if}
</dialog>
