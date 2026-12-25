<script lang="ts">
	import Copy from 'phosphor-svelte/lib/Copy';
	import Check from 'phosphor-svelte/lib/Check';
	import { call, ApiFail } from '$lib/rfq/client';
	import type { BankView } from '$lib/orders/types';

	let { details, orderId, reference, canCopy }: { details: BankView; orderId: string; reference?: string; canCopy: boolean } = $props();
	type K = 'holder' | 'bank' | 'account' | 'swift';
	const rows: Array<[K, string]> = [['holder', 'Account holder'], ['bank', 'Bank'], ['account', 'IBAN or account'], ['swift', 'SWIFT or BIC']];
	let done = $state<string | null>(null);
	let busy = $state<string | null>(null);
	let note = $state('');
	let peek = $state<{ field: K; value: string } | null>(null);
	let timer: ReturnType<typeof setTimeout> | undefined;

	function clearPeek() {
		peek = null;
		clearTimeout(timer);
	}
	$effect(() => {
		const hide = () => document.visibilityState === 'hidden' && clearPeek();
		document.addEventListener('visibilitychange', hide);
		return () => {
			document.removeEventListener('visibilitychange', hide);
			clearPeek();
		};
	});
	/** The real value is asked for at the click, goes straight to the clipboard, and is not kept. */
	async function copy(field: K, e: MouseEvent) {
		if (!e.isTrusted || busy) return;
		busy = field;
		note = '';
		try {
			let value: string | null = (await call<{ value: string }>('POST', `orders/${orderId}/payment-instructions/reveal`, { field })).value;
			try {
				await navigator.clipboard.writeText(value);
				done = field;
				setTimeout(() => (done = null), 1500);
			} catch {
				note = 'Your browser blocked copying. Type the value from the bank card.';
			}
			value = null;
		} catch (err) {
			note = err instanceof ApiFail && err.status === 429 ? 'Too many copies. Try again in a few minutes.' : 'Could not copy. Try again.';
		} finally {
			busy = null;
		}
	}
	async function show(field: K, e: MouseEvent) {
		if (!e.isTrusted) return;
		try {
			peek = { field, value: (await call<{ value: string }>('POST', `orders/${orderId}/payment-instructions/reveal`, { field })).value };
			clearTimeout(timer);
			timer = setTimeout(clearPeek, 10_000);
		} catch {
			note = 'Could not show the value. Try again.';
		}
	}
</script>

<dl class="od-bank" data-lpignore="true">
	{#each rows as [k, label] (k)}
		<div>
			<dt>{label}</dt>
			<dd class:od-mono={k === 'account' || k === 'swift'}>{details[k]}</dd>
			{#if canCopy}
				<button type="button" class="od-copy" aria-label="Copy {label}" onclick={(e) => void copy(k, e)}>
					{#if done === k}<Check size={18} weight="bold" aria-hidden="true" />{:else}<Copy size={18} aria-hidden="true" weight="duotone" />{/if}
				</button>
			{/if}
		</div>
	{/each}
	{#if reference}<div><dt>Reference</dt><dd class="od-mono">{reference}</dd></div>{/if}
</dl>
<p class="sr" role="status">{done ? `${rows.find((r) => r[0] === done)?.[1]} copied` : ''}</p>
{#if note}
	<p class="od-note" role="status">{note} {#if canCopy && note.startsWith('Your browser')}<button type="button" class="linkbtn" onclick={(e) => void show('account', e)}>Show for 10 seconds</button>{/if}</p>
{/if}
{#if peek}<p class="od-bank od-mono" role="status" style="padding:12px 16px">{peek.value}</p>{/if}
