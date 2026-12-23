<script lang="ts">
	import type { TaskT } from '$lib/orders/types';
	import { dueText, taskText } from '$lib/orders/format';

	let { tasks, now, href }: { tasks: TaskT[]; now: number; href: (t: TaskT) => string | null } = $props();
</script>

<ul class="od-tasks">
	{#each tasks as t (t.id)}
		{@const due = dueText(t.due_at, now)}
		{@const to = href(t)}
		<li>
			<span><b>{taskText(t.title_key)}</b>{#if due.text}<small class={due.tone}>{due.text}</small>{/if}</span>
			{#if to}<a class="btn btn-o" href={to}>Open</a>{/if}
		</li>
	{/each}
</ul>
