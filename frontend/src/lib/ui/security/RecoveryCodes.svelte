<script lang="ts">
	import Copy from 'phosphor-svelte/lib/Copy';
	import DownloadSimple from 'phosphor-svelte/lib/DownloadSimple';
	import Printer from 'phosphor-svelte/lib/Printer';
	import Warning from 'phosphor-svelte/lib/Warning';
	import Button from '$lib/ui/Button.svelte';
	import { toasts } from '$lib/market/state.svelte';

	let { codes, saved = $bindable(false) }: { codes: string[]; saved: boolean } = $props();

	async function copy() {
		try {
			await navigator.clipboard.writeText(codes.join('\n'));
			toasts.push('Codes copied');
		} catch {
			toasts.push('Could not copy. Select the codes and copy them by hand.');
		}
	}
	function download() {
		const text = `SAUDARO recovery codes\nEach code works once. Keep them somewhere safe and private.\n\n${codes.join('\n')}\n`;
		const url = URL.createObjectURL(new Blob([text], { type: 'text/plain' }));
		const a = document.createElement('a');
		a.href = url;
		a.download = 'saudaro-recovery-codes.txt';
		a.click();
		URL.revokeObjectURL(url);
	}
	function print() {
		window.print();
	}
</script>

<div class="rc">
	<p class="warn"><Warning size={18} weight="duotone" aria-hidden="true" /> Save these 10 codes now. Each works once, and we cannot show them again.</p>
	<ul class="grid" aria-label="Recovery codes">
		{#each codes as c (c)}<li><code>{c}</code></li>{/each}
	</ul>
	<div class="row g8 wrapf">
		<Button variant="outline" size="sm" onclick={copy}><Copy size={16} aria-hidden="true" weight="duotone" /> Copy</Button>
		<Button variant="outline" size="sm" onclick={download}><DownloadSimple size={16} aria-hidden="true" weight="duotone" /> Download .txt</Button>
		<Button variant="outline" size="sm" onclick={print}><Printer size={16} aria-hidden="true" weight="duotone" /> Print</Button>
	</div>
	<label class="saved-chk"><input type="checkbox" bind:checked={saved} /> I have saved these codes</label>
</div>

<style>
	.rc { display: flex; flex-direction: column; gap: 14px; }
	.warn { display: flex; gap: 8px; align-items: flex-start; margin: 0; padding: 10px 12px; border-radius: 10px; background: #fff7e6; color: #7a4b00; font-size: 13.5px; }
	.grid { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
	li { background: var(--s2, #f4f6fb); border: 1px solid var(--line, #e3e7f0); border-radius: 10px; padding: 9px 10px; text-align: center; }
	code { font: 600 14px ui-monospace, monospace; letter-spacing: 0.04em; }
	.saved-chk { display: flex; gap: 8px; align-items: center; font-size: 14px; cursor: pointer; }
	.saved-chk input { width: 18px; height: 18px; accent-color: var(--brand); }
	@media print { .rc :global(button), .saved-chk { display: none; } }
	@media (max-width: 420px) { .grid { grid-template-columns: 1fr; } }
</style>
