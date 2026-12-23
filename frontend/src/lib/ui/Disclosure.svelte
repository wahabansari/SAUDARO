<script lang="ts">
	import type { Snippet } from 'svelte';
	import { Accordion } from 'bits-ui';
	import CaretDown from 'phosphor-svelte/lib/CaretDown';

	/** One collapsible block (Bits UI accordion with a single item). */
	let { open = $bindable(false), head, children, class: cls = '' }: { open?: boolean; head: Snippet; children: Snippet; class?: string } = $props();
</script>

<Accordion.Root type="single" value={open ? 'x' : ''} onValueChange={(v) => (open = v === 'x')} class="ac-root {cls}">
	<Accordion.Item value="x" class="ac-i">
		<Accordion.Header class="ac-h"><Accordion.Trigger class="ac-t"><span class="ac-head">{@render head()}</span><CaretDown size={16} class="ac-c" aria-hidden="true" /></Accordion.Trigger></Accordion.Header>
		<Accordion.Content class="ac-b"><div class="ac-in">{@render children()}</div></Accordion.Content>
	</Accordion.Item>
</Accordion.Root>

<style>
	.ac-head {
		display: flex;
		flex: 1;
		justify-content: space-between;
		align-items: center;
		gap: 12px;
	}
</style>
