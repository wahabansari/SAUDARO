<script lang="ts">
	/** Questions as native details elements: they work without JavaScript and with Enter and Space. Answers are plain text. */
	let { items, group }: { items: Array<{ q: string; a: string }>; group?: string } = $props();
	function one(e: Event) {
		// On phones only one item stays open in a group.
		if (!group || !matchMedia('(max-width:560px)').matches) return;
		const d = e.currentTarget as HTMLDetailsElement;
		if (!d.open) return;
		d.parentElement?.querySelectorAll('details[open]').forEach((o) => o !== d && o.removeAttribute('open'));
	}
</script>

<div class="m6-acc">
	{#each items as it (it.q)}
		<details ontoggle={one}>
			<summary>{it.q}</summary>
			<div class="ans">{it.a}</div>
		</details>
	{/each}
</div>
