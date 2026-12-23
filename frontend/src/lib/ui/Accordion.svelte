<script lang="ts">
	import { Accordion } from 'bits-ui';
	import CaretDown from 'phosphor-svelte/lib/CaretDown';

	/** A list of questions and answers (Bits UI accordion, grey headers). Answers are plain text. */
	let { items, open = [] }: { items: Array<{ q: string; a: string }>; open?: string[] } = $props();
	let value = $state<string[]>([]);
	$effect.pre(() => {
		value = [...open];
	});
</script>

<Accordion.Root type="multiple" bind:value class="ac-root">
	{#each items as it (it.q)}
		<Accordion.Item value={it.q} class="ac-i">
			<Accordion.Header class="ac-h"><Accordion.Trigger class="ac-t">{it.q}<CaretDown size={16} class="ac-c" aria-hidden="true" /></Accordion.Trigger></Accordion.Header>
			<Accordion.Content class="ac-b"><div class="ac-in">{it.a}</div></Accordion.Content>
		</Accordion.Item>
	{/each}
</Accordion.Root>
