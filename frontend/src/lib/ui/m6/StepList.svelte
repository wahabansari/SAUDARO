<script lang="ts">
	export interface Step { title: string; text: string; you?: string; get?: string }
	let { steps }: { steps: Step[] } = $props();
</script>

<ol class="m6-steps">
	{#each steps as s, i (s.title)}
		<li>
			<span class="n" aria-hidden="true">{i + 1}</span>
			<div>
				<b>{s.title}</b>
				<span>{s.text}</span>
				{#if s.you || s.get}
					<dl>
						{#if s.you}<dt>You do</dt><dd>{s.you}</dd>{/if}
						{#if s.get}<dt>You get</dt><dd>{s.get}</dd>{/if}
					</dl>
				{/if}
			</div>
		</li>
	{/each}
</ol>
