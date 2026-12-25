<script lang="ts">
	export interface Step { title: string; text: string; you?: string; get?: string }
	let { steps }: { steps: Step[] } = $props();
</script>

<ol class="m6-steps">
	{#each steps as s, i (s.title)}
		<li>
			<span class="n" aria-hidden="true">{i + 1}</span>
			<div class="sb">
				<h3>{s.title}</h3>
				<p>{s.text}</p>
				{#if s.you || s.get}
					<div class="yg">
						{#if s.you}<div class="y"><small>You do</small><span>{s.you}</span></div>{/if}
						{#if s.get}<div class="g"><small>You get</small><span>{s.get}</span></div>{/if}
					</div>
				{/if}
			</div>
		</li>
	{/each}
</ol>
