<script lang="ts">
	import Button from '$lib/ui/Button.svelte';
	import Dialog from '$lib/ui/rfq/Dialog.svelte';
	import { formatMoney } from '$lib/orders/format';
	import { dayText } from '$lib/m6/text';
	import type { EstimateRow } from '$lib/m6/types';

	interface Props {
		signedIn: boolean;
		items: EstimateRow[];
		canDelete: boolean;
		onopen: (id: string) => void;
		ondelete: (id: string) => Promise<void>;
		next: string;
	}
	let { signedIn, items, canDelete, onopen, ondelete, next }: Props = $props();
	let asking = $state<EstimateRow | null>(null);
	let dlg = $state(false);
	let busy = $state(false);
	async function confirm() {
		if (!asking) return;
		busy = true;
		try { await ondelete(asking.id); } finally { busy = false; dlg = false; asking = null; }
	}
</script>

<section class="card" style="padding:16px;margin-top:16px" aria-labelledby="est-h">
	<h2 id="est-h" style="font-size:16px">Your saved estimates</h2>
	{#if !signedIn}
		<p class="muted"><a href="/login?next={encodeURIComponent(next)}">Sign in</a> to save estimates.</p>
	{:else if !items.length}
		<p class="muted">Nothing saved yet. Use Save estimate under the result.</p>
	{:else}
		<ul style="list-style:none;padding:0;margin:8px 0 0;display:flex;flex-direction:column;gap:8px">
			{#each items as e (e.id)}
				<li class="bar-in" style="display:grid;grid-template-columns:1fr auto;gap:8px;align-items:center;padding:8px 0;border-bottom:1px solid var(--line)">
					<span style="min-width:0;overflow-wrap:anywhere"><b dir="auto">{e.name}</b><br /><span class="note">{dayText(e.created_at)}{#if e.total && e.currency} · {formatMoney(e.total, e.currency)}{/if}</span></span>
					<span style="display:flex;gap:6px">
						<Button variant="outline" size="sm" onclick={() => onopen(e.id)}>Open</Button>
						{#if canDelete}<Button variant="text" size="sm" onclick={() => { asking = e; dlg = true; }}>Delete</Button>{/if}
					</span>
				</li>
			{/each}
		</ul>
	{/if}
</section>

<Dialog bind:open={dlg} title="Delete this estimate?" {busy}>
	<p style="padding:0 4px">"{asking?.name}" will be removed. This cannot be undone.</p>
	<div style="display:flex;gap:8px;justify-content:flex-end;padding:8px 4px">
		<Button variant="outline" disabled={busy} onclick={() => (dlg = false)}>Keep it</Button>
		<Button loading={busy} onclick={confirm}>Delete</Button>
	</div>
</Dialog>
