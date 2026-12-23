<script lang="ts">
	import type { ActivityT } from '$lib/orders/types';
	import { activityText, actorText, dateTime } from '$lib/orders/format';

	let { items }: { items: ActivityT[] } = $props();
</script>

{#if items.length}
	<ul class="od-act">
		{#each items as e (e.id)}
			<li class="rq-pulse"><span class="pt"></span><span>{activityText(e)}<small>{actorText(e)} · {dateTime(e.at)}</small></span></li>
		{/each}
	</ul>
{:else}
	<p class="od-note">Nothing has happened yet.</p>
{/if}
