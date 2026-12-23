<script lang="ts" module>
	export interface CarouselControls {
		prev: () => void;
		next: () => void;
		canPrev: boolean;
		canNext: boolean;
	}
</script>

<script lang="ts">
	import type { Snippet } from 'svelte';
	import CaretLeft from 'phosphor-svelte/lib/CaretLeft';
	import CaretRight from 'phosphor-svelte/lib/CaretRight';
	import emblaCarousel, { type EmblaCarouselType } from 'embla-carousel';

	// Embla carousel. The parent binds `controls` to drive its own previous and next buttons.
	let { children, controls = $bindable({ prev: () => {}, next: () => {}, canPrev: false, canNext: true }), label }: { children: Snippet; controls?: CarouselControls; label: string } = $props();

	function embla(node: HTMLElement) {
		const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
		const api: EmblaCarouselType = emblaCarousel(node, { align: 'start', containScroll: 'trimSnaps', dragFree: false, slidesToScroll: 1, duration: reduce ? 0 : 28 });
		const sync = () => {
			controls = { prev: () => api.scrollPrev(), next: () => api.scrollNext(), canPrev: api.canScrollPrev(), canNext: api.canScrollNext() };
		};
		api.on('init', sync).on('select', sync).on('reInit', sync);
		sync();
		return { destroy: () => api.destroy() };
	}
</script>

<div class="cw">
	<button class="nav l" type="button" aria-label="Previous" disabled={!controls.canPrev} onclick={() => controls.prev()}><CaretLeft size={18} weight="bold" aria-hidden="true" /></button>
	<div class="emb" use:embla role="region" aria-roledescription="carousel" aria-label={label}>
		<div class="ec">{@render children()}</div>
	</div>
	<button class="nav r" type="button" aria-label="Next" disabled={!controls.canNext} onclick={() => controls.next()}><CaretRight size={18} weight="bold" aria-hidden="true" /></button>
</div>

<style>
	.cw {
		position: relative;
	}
	/* Arrows sit on the left and right edges, centred on the cards, and fade away when there is nowhere to scroll. */
	.nav {
		position: absolute;
		top: calc(50% - 12px);
		z-index: 2;
		width: 44px;
		height: 44px;
		margin-top: -22px;
		display: grid;
		place-items: center;
		border-radius: 50%;
		border: 1px solid var(--line, #e8eef7);
		background: #fff;
		color: var(--ink);
		box-shadow: 0 8px 24px -8px rgba(11, 27, 58, 0.35);
		cursor: pointer;
		transition: opacity 0.2s ease, transform 0.22s var(--ease-out), background-color 0.18s ease, color 0.18s ease;
	}
	.nav.l {
		left: -22px;
	}
	.nav.r {
		right: -22px;
	}
	.nav:hover:not(:disabled) {
		background: var(--brand);
		color: #fff;
		transform: scale(1.06);
	}
	.nav:disabled {
		opacity: 0;
		pointer-events: none;
	}
	@media (max-width: 1280px) {
		.nav.l {
			left: -8px;
		}
		.nav.r {
			right: -8px;
		}
	}
	@media (max-width: 640px) {
		.nav {
			display: none;
		}
	}
	.emb {
		overflow: hidden;
		margin: -8px -4px;
		padding: 8px 4px 20px;
		cursor: grab;
	}
	.emb:active {
		cursor: grabbing;
	}
	.ec {
		display: flex;
		gap: 16px;
		touch-action: pan-y pinch-zoom;
	}
	.ec > :global(.slide) {
		flex: 0 0 calc((100% - 48px) / 4);
		min-width: 0;
		display: flex;
	}
	.ec > :global(.slide) > :global(*) {
		width: 100%;
	}
	@media (max-width: 1100px) {
		.ec > :global(.slide) {
			flex-basis: calc((100% - 32px) / 3);
		}
	}
	@media (max-width: 820px) {
		.ec > :global(.slide) {
			flex-basis: calc((100% - 16px) / 2);
		}
	}
	@media (max-width: 520px) {
		.ec > :global(.slide) {
			flex-basis: 82%;
		}
	}
</style>
