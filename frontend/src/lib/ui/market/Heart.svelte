<script lang="ts">
	import Heart from 'phosphor-svelte/lib/Heart';
	import { saved } from '$lib/market/state.svelte';
	let { kind, id, label }: { kind: 'products' | 'stores'; id: string; label: string } = $props();
	const on = $derived(saved.has(kind, id));
</script>

<button
	type="button"
	class="fav ibtn"
	class:on
	style="width:32px;height:32px"
	aria-pressed={on}
	aria-label={on ? `Remove ${label} from saved` : `Save ${label}`}
	onclick={(e) => {
		e.preventDefault();
		e.stopPropagation();
		void saved.toggle(kind, id);
	}}
>
	<Heart size={16} weight={on ? 'fill' : 'duotone'} color={on ? '#D64545' : 'currentColor'} aria-hidden="true" />
</button>

<style>
	.on {
		animation: pop 220ms var(--ease-out);
	}
	@keyframes pop {
		50% {
			transform: scale(1.25);
		}
	}
	@media (prefers-reduced-motion: reduce) {
		.on {
			animation: none;
		}
	}
</style>
