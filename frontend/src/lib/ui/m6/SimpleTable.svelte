<script lang="ts">
	/** A real table. The box scrolls sideways on phones and the first column stays in view. Cells are plain text. */
	let { caption, head, rows }: { caption: string; head: string[]; rows: string[][] } = $props();
</script>

<div class="m6-tw" role="region" aria-label={caption} tabindex="0">
	<table>
		<caption class="vh">{caption}</caption>
		<thead><tr>{#each head as h (h)}<th scope="col">{h}</th>{/each}</tr></thead>
		<tbody>
			{#each rows as row, i (i)}
				<tr>
					{#each row as cell, j (j)}
						{#if j === 0}<th scope="row">{cell}</th>{:else}<td>{cell}</td>{/if}
					{/each}
				</tr>
			{/each}
		</tbody>
	</table>
</div>
