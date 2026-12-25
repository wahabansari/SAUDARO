<script lang="ts">
	import type { Snippet } from 'svelte';
	import { Dialog as Bits } from 'bits-ui';
	import X from 'phosphor-svelte/lib/X';

	/** The site's modal (Bits UI dialog). Every dialog uses this one look: grey header, close button, body, optional footer. */
	interface Props {
		open: boolean;
		title: string;
		busy?: boolean;
		wide?: boolean;
		onclose?: () => void;
		children: Snippet;
	}
	let { open = $bindable(), title, busy = false, wide = false, onclose, children }: Props = $props();

	function change(next: boolean) {
		if (!next && busy) return; // while a request runs, nothing closes the dialog
		open = next;
		if (!next) onclose?.();
	}
</script>

<Bits.Root {open} onOpenChange={change}>
	<Bits.Portal>
		<Bits.Overlay class="md-ov" />
		<Bits.Content class="rq-dlg {wide ? 'wide' : ''}" aria-describedby={undefined} interactOutsideBehavior={busy ? 'ignore' : 'close'} escapeKeydownBehavior={busy ? 'ignore' : 'close'}>
			<div class="rq-dlg-in">
				<header>
					<Bits.Title class="md-t">{title}</Bits.Title>
					<Bits.Close class="mx" aria-label="Close" disabled={busy}><X size={18} aria-hidden="true" weight="duotone" /></Bits.Close>
				</header>
				{@render children()}
			</div>
		</Bits.Content>
	</Bits.Portal>
</Bits.Root>
