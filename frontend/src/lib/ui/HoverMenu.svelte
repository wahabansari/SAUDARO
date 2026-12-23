<script lang="ts">
	import { Popover } from 'bits-ui';
	import { afterNavigate } from '$app/navigation';
	import type { Snippet } from 'svelte';

	/**
	 * A menu that opens when the pointer rests on its trigger, stays open while the pointer is over the trigger or the
	 * panel, and closes a moment after it leaves. Keyboard, focus and Escape come from Bits UI.
	 * `anchor` lets a wide panel centre on something other than its own trigger (the header, for example).
	 */
	interface Props {
		align?: 'start' | 'center' | 'end';
		anchor?: HTMLElement | null;
		offset?: number;
		width?: string;
		panelClass?: string;
		/** Spans the full width of `anchor` (the header), like a site-wide mega menu. */
		full?: boolean;
		trigger: Snippet<[{ open: boolean; props: Record<string, unknown> }]>;
		panel: Snippet<[{ close: () => void }]>;
	}
	let { align = 'start', anchor = null, offset = 4, width, panelClass = '', full = false, trigger, panel }: Props = $props();

	let open = $state(false);
	let timer: ReturnType<typeof setTimeout> | undefined;
	const enter = () => {
		clearTimeout(timer);
		timer = setTimeout(() => (open = true), 60);
	};
	const leave = () => {
		clearTimeout(timer);
		timer = setTimeout(() => (open = false), 220);
	};
	const close = () => {
		clearTimeout(timer);
		open = false;
	};
	afterNavigate(close);
</script>

<Popover.Root bind:open>
	<div class="hm" role="presentation" onpointerenter={enter} onpointerleave={leave}>
		<Popover.Trigger>
			{#snippet child({ props })}
				{@render trigger({ open, props })}
			{/snippet}
		</Popover.Trigger>
	</div>
	<Popover.Portal>
		<Popover.Content
			class="hm-pop {full ? 'hm-full' : ''} {panelClass}"
			style={width ? `--w:${width}` : undefined}
			side="bottom"
			{align}
			sideOffset={offset}
			collisionPadding={full ? 0 : 12}
			avoidCollisions={!full}
			customAnchor={anchor}
			trapFocus={false}
			onOpenAutoFocus={(e) => e.preventDefault()}
			onCloseAutoFocus={(e) => e.preventDefault()}
			onpointerenter={enter}
			onpointerleave={leave}
			onclick={(e) => {
				if ((e.target as HTMLElement).closest('a[href]')) close();
			}}
		>
			{@render panel({ close })}
		</Popover.Content>
	</Popover.Portal>
</Popover.Root>

<style>
	.hm {
		display: inline-flex;
	}
	:global(.hm-pop) {
		z-index: 95;
		width: min(var(--w, 300px), calc(100vw - 24px));
		background: #fff;
		border-radius: 8px;
		overflow: hidden;
		box-shadow: 0 0 0 1px rgba(11, 27, 58, 0.06), 0 10px 24px -10px rgba(11, 27, 58, 0.14);
		transform-origin: var(--bits-popover-content-transform-origin);
		outline: none;
	}
	:global(.hm-pop[data-state='open']) {
		animation: hm-in 0.2s cubic-bezier(0.2, 0.8, 0.2, 1);
	}
	:global(.hm-pop[data-state='closed']) {
		animation: hm-out 0.14s ease forwards;
	}
	:global(.hm-pop.hm-full) {
		width: var(--bits-popover-anchor-width);
		border-radius: 10px;
		box-shadow: 0 0 0 1px rgba(11, 27, 58, 0.06), 0 14px 30px -14px rgba(11, 27, 58, 0.16);
	}
	:global(.hm-pop.hm-full[data-state='open']) {
		animation: hm-fade 0.2s ease;
	}
	:global(.hm-pop.hm-full[data-state='closed']) {
		animation: hm-fade-out 0.14s ease forwards;
	}
	@keyframes hm-fade {
		from {
			opacity: 0;
			transform: translateY(-8px);
		}
	}
	@keyframes hm-fade-out {
		to {
			opacity: 0;
			transform: translateY(-6px);
		}
	}
	@keyframes hm-in {
		from {
			opacity: 0;
			transform: translateY(-6px) scale(0.98);
		}
	}
	@keyframes hm-out {
		to {
			opacity: 0;
			transform: translateY(-4px) scale(0.985);
		}
	}
	@media (prefers-reduced-motion: reduce) {
		:global(.hm-pop[data-state]) {
			animation: none;
		}
	}
</style>
