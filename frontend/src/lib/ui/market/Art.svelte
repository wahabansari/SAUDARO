<script lang="ts">
	import type { Snippet } from 'svelte';
	import ImageIcon from 'phosphor-svelte/lib/Image';
	import type { ImageUrls } from '$lib/market/types';
	interface Props { image?: ImageUrls | null; alt: string; ratio?: 'r43' | 'r11' | 'r169'; label?: string; sizes?: string; children?: Snippet }
	let { image = null, alt, ratio = 'r43', label = '', sizes = '(max-width: 820px) 100vw, 320px', children }: Props = $props();
</script>

<div class="art {ratio}">
	{#if image}
		<img
			src={image.medium}
			srcset="{image.thumb} 240w, {image.medium} 600w, {image.large} 1200w"
			{sizes}
			{alt}
			loading="lazy"
			decoding="async"
		/>
	{:else}
		<ImageIcon size={28} weight="duotone" aria-hidden="true" />
		{#if label}<span>{label}</span>{/if}
	{/if}
	{@render children?.()}
</div>

<style>
	img {
		position: absolute;
		inset: 0;
		width: 100%;
		height: 100%;
		object-fit: cover;
		color: transparent; /* a failed image shows the tinted box, not its alt text */
		transition: transform 300ms var(--ease-std);
	}
	:global(.pc:hover) img {
		transform: scale(1.03);
	}
	@media (prefers-reduced-motion: reduce) {
		img {
			transition: none;
		}
		:global(.pc:hover) img {
			transform: none;
		}
	}
</style>
