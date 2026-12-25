<script lang="ts">
	import type { Component, Snippet } from 'svelte';
	// A centred message with an icon. The title and text say what this section is, not a generic "no data".
	let { icon: Icon, title, text, tone = 'neutral', children }: { icon: Component<{ size?: number; weight?: 'duotone' }>; title: string; text?: string; tone?: 'neutral' | 'warn'; children?: Snippet } = $props();
</script>

<div class="state {tone}" role="status">
	<span class="ic"><Icon size={40} weight="duotone" /></span>
	<b>{title}</b>
	{#if text}<p class="muted">{text}</p>{/if}
	{#if children}<div class="row g8 wrapf" style="justify-content:center">{@render children()}</div>{/if}
</div>

<style>
	.state {
		display: flex;
		flex-direction: column;
		align-items: center;
		text-align: center;
		gap: 4px;
		padding: 48px 24px;
		border: 1px dashed var(--line2);
		border-radius: 16px;
		background: var(--s1);
		animation: pop 0.4s var(--ease-out) both;
	}
	.ic {
		width: 84px;
		height: 84px;
		border-radius: 50%;
		display: flex;
		align-items: center;
		justify-content: center;
		background: #d9e5fc;
		color: #2f5fc4;
		box-shadow: 0 0 0 8px #e9f0fd, 0 10px 22px -8px rgba(47, 95, 196, 0.35);
		margin-bottom: 25px;
	}
	.warn .ic {
		background: var(--warn-bg);
		color: #9a5b00;
		box-shadow: 0 0 0 8px #fff3d666;
	}
	b {
		font-size: 17px;
		font-weight: 600;
	}
	p {
		max-width: 440px;
		margin: 0;
	}
	.state :global(.row) {
		margin-top: 14px;
	}
	@keyframes pop {
		from {
			opacity: 0;
			transform: translateY(8px) scale(0.98);
		}
	}
</style>
