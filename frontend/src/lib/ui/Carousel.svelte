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

<div class="emb" use:embla role="region" aria-roledescription="carousel" aria-label={label}>
	<div class="ec">{@render children()}</div>
</div>

<style>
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
