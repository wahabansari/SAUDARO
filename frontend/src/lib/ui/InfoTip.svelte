<script lang="ts">
	import { Popover } from 'bits-ui';
	import Question from 'phosphor-svelte/lib/Question';

	/** Small "?" button next to a label; click or tap opens a short explanation. */
	let { text, label }: { text: string; label: string } = $props();
</script>

<Popover.Root>
	<Popover.Trigger type="button" class="itip" aria-label="About {label}">
		<Question size={15} weight="bold" aria-hidden="true" />
	</Popover.Trigger>
	<Popover.Portal>
		<Popover.Content class="itip-c" side="top" align="start" sideOffset={8} collisionPadding={12} trapFocus={false}>
			{text}
		</Popover.Content>
	</Popover.Portal>
</Popover.Root>

<style>
	:global(.itip) {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		width: 18px;
		height: 18px;
		padding: 0;
		border: 1.5px solid #9aa8bd;
		border-radius: 50%;
		background: #fff;
		color: #7a8aa3;
		cursor: pointer;
		flex: none;
		transition: color 0.15s, border-color 0.15s, background-color 0.15s;
	}
	:global(.itip:hover),
	:global(.itip[data-state='open']) {
		color: var(--brand);
		border-color: var(--brand);
		background: var(--tint);
	}
	:global(.itip:focus-visible) {
		outline: none;
		box-shadow: var(--focus-shadow);
	}
	:global(.itip-c) {
		z-index: 300;
		max-width: 280px;
		padding: 10px 14px;
		border-radius: 8px;
		background: #0b1b3a;
		color: #fff;
		font-size: 12.5px;
		font-weight: 400;
		line-height: 1.5;
		box-shadow: 0 8px 24px rgba(11, 27, 58, 0.28);
		animation: ant-in 0.15s ease;
	}
</style>
