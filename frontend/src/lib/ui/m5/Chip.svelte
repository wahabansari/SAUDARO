<script lang="ts">
	import { STATUS } from '$lib/m5/format';
	let { status, table = STATUS }: { status: string; table?: Record<string, [string, string]> } = $props();
	const info = $derived(table[status] ?? [status.replace(/_/g, ' '), '']);
</script>

<span class="od-chip {info[1]}">{info[0]}</span>
