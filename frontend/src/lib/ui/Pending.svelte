<script lang="ts">
	import { onMount, type Component } from 'svelte';
	import Hourglass from 'phosphor-svelte/lib/Hourglass';
	import Skeleton from './Skeleton.svelte';
	import StateMessage from './StateMessage.svelte';

	// Shows the shape of the content while the API answers. After two seconds a centred note says it is still on its way.
	let { kind = 'cards', count = 4, what = 'this section', icon = Hourglass }: { kind?: 'cards' | 'tiles' | 'rows' | 'stores'; count?: number; what?: string; icon?: Component<{ size?: number; weight?: 'duotone' }> } = $props();
	let slow = $state(false);
	onMount(() => {
		const t = setTimeout(() => (slow = true), 2000);
		return () => clearTimeout(t);
	});
</script>

<div class="pend" class:slow aria-busy="true">
	<div class="under"><Skeleton {kind} {count} /></div>
	{#if slow}
		<div class="over"><StateMessage {icon} title="Still loading {what}" text="This is taking longer than usual. It will appear here as soon as it is ready." /></div>
	{/if}
</div>

<style>
	.pend {
		position: relative;
	}
	.slow .under {
		opacity: 0.35;
		filter: blur(1.5px);
		transition: opacity 0.3s;
	}
	.over {
		position: absolute;
		inset: 0;
		display: flex;
		align-items: center;
		justify-content: center;
		padding: 16px;
	}
	.over :global(.state) {
		background: #fffffff2;
		box-shadow: 0 18px 40px -24px #0b1b3a55;
	}
</style>
