<script lang="ts">
	import { Select } from 'bits-ui';
	import CaretDown from 'phosphor-svelte/lib/CaretDown';
	import Check from 'phosphor-svelte/lib/Check';

	/** The site's dropdown (Bits UI Select, styled to match). Rows run edge to edge and hover with a plain background. */
	interface Props {
		value: string;
		options: Array<[string, string]>;
		onchange?: (value: string) => void;
		label: string;
		placeholder?: string;
		size?: 'sm' | 'md' | 'lg';
		pill?: boolean;
		width?: string;
		align?: 'start' | 'end';
		name?: string;
		fill?: boolean;
		anchor?: HTMLElement | null;
		id?: string;
		invalid?: boolean;
		disabled?: boolean;
		/** Sits inside a field container that already draws the border. */
		bare?: boolean;
		muted?: boolean;
		labelledby?: string;
	}
	let { value = $bindable(), options, onchange, label, placeholder = 'Select', size = 'md', pill = false, width, align = 'start', name, fill = false, id, invalid = false, disabled = false, bare = false, muted = false, labelledby, anchor = null }: Props = $props();
	const current = $derived(options.find(([v]) => v === value)?.[1] ?? placeholder);
</script>

<Select.Root type="single" {disabled} {name} {value} onValueChange={(v) => { value = v; onchange?.(v); }} items={options.map(([v, l]) => ({ value: v, label: l }))}>
	<Select.Trigger {id} class="sel-t {size} {pill ? 'pill' : ''} {fill ? 'fill' : ''} {bare ? 'bare' : ''} {muted ? 'muted' : ''}" aria-labelledby={labelledby} aria-invalid={invalid ? 'true' : undefined} aria-label={labelledby ? undefined : label} style={width ? `width:${width}` : undefined}>
		<span class="sel-v">{current}</span>
		<CaretDown size={14} class="sel-c" aria-hidden="true" />
	</Select.Trigger>
	<Select.Portal>
		<Select.Content class="sel-p" sideOffset={4} align="start" customAnchor={anchor} collisionPadding={12}>
			<Select.Viewport class="sel-vp">
				{#each options as [v, l] (v)}
					<Select.Item class="sel-i" value={v} label={l}>
						{#snippet children({ selected })}
							<span>{l}</span>
							{#if selected}<Check size={14} weight="bold" aria-hidden="true" />{/if}
						{/snippet}
					</Select.Item>
				{/each}
			</Select.Viewport>
		</Select.Content>
	</Select.Portal>
</Select.Root>

<style>
	:global(.sel-t) {
		display: inline-flex;
		align-items: center;
		justify-content: space-between;
		gap: 10px;
		min-width: 0;
		height: 42px;
		padding: 0 14px;
		border: 1px solid var(--line2, #d7e0ee);
		border-radius: 10px;
		background: #fff;
		color: var(--ink);
		font: 500 14px var(--font);
		cursor: pointer;
		text-align: left;
	}
	:global(.sel-t.sm) {
		height: 36px;
		font-size: 13px;
	}
	:global(.sel-t.fill) {
		width: 100%;
		min-height: 44px;
		border-color: var(--line2);
		background: transparent;
		border-radius: var(--r-lg);
	}
	:global(.sel-t.fill:hover) {
		background: transparent;
		border-color: #b9c7de;
	}
	:global(.sel-t.fill[data-state='open']),
	:global(.sel-t.fill:focus-visible) {
		background: transparent;
		border-color: var(--brand);
		box-shadow: var(--focus-shadow);
	}
	:global(.sel-t[aria-invalid='true']) {
		box-shadow: 0 0 0 1.5px var(--bad);
	}
	:global(.sel-t.pill) {
		border-radius: 999px;
	}
	:global(.sel-t.muted .sel-v) {
		color: var(--placeholder, #94a0b4);
	}
	:global(.sel-t[data-disabled]) {
		opacity: 0.6;
		cursor: not-allowed;
	}
	:global(.sel-t.lg) {
		height: 46px;
		font-size: 16px;
	}
	:global(.inp .sel-t.bare) {
		width: 100%;
		height: 100%;
		min-height: 0;
		padding: 0;
		border: 0;
		background: transparent;
		box-shadow: none;
		border-radius: 0;
	}
	:global(.sel-t:hover) {
		border-color: #b9c7de;
	}
	:global(.sel-t[data-state='open']) {
		border-color: var(--brand);
		box-shadow: var(--focus-shadow);
	}
	:global(.sel-t:focus-visible) {
		outline: none;
		border-color: var(--brand);
		box-shadow: var(--focus-shadow);
	}
	.sel-v {
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	:global(.sel-c) {
		flex: none;
		color: var(--muted);
		transition: transform 0.22s var(--ease-out);
	}
	:global(.sel-t[data-state='open'] .sel-c) {
		transform: rotate(180deg);
	}
	:global(.sel-p) {
		z-index: 120;
		min-width: var(--bits-select-anchor-width);
		max-height: min(240px, var(--bits-select-content-available-height));
		overflow: hidden;
		background: #fff;
		border-radius: 8px;
		box-shadow: 0 0 0 1px rgba(11, 27, 58, 0.06), 0 8px 20px -10px rgba(11, 27, 58, 0.14);
		transform-origin: var(--bits-select-content-transform-origin);
	}
	:global(.sel-p[data-state='open']) {
		animation: sel-in 0.18s cubic-bezier(0.2, 0.8, 0.2, 1);
	}
	:global(.sel-p[data-state='closed']) {
		animation: sel-out 0.12s ease forwards;
	}
	:global(.sel-vp) {
		padding: 0;
		max-height: min(240px, var(--bits-select-content-available-height)) !important;
		overflow-y: auto !important;
	}
	/* Only a thin thumb, shown on hover, no arrows or track (Chrome and Safari; Firefox gets its thin bar below). */
	:global(.sel-vp::-webkit-scrollbar) {
		width: 6px;
		background: transparent;
	}
	:global(.sel-vp::-webkit-scrollbar-button),
	:global(.sel-vp::-webkit-scrollbar-track),
	:global(.sel-vp::-webkit-scrollbar-corner) {
		display: none;
		background: transparent;
	}
	:global(.sel-vp::-webkit-scrollbar-thumb) {
		background: transparent;
		border-radius: 6px;
	}
	:global(.sel-vp:hover::-webkit-scrollbar-thumb) {
		background: #d5dbe6;
	}
	:global(.sel-vp:hover::-webkit-scrollbar-thumb:hover) {
		background: #bcc5d4;
	}
	@supports not selector(::-webkit-scrollbar) {
		:global(.sel-vp) {
			scrollbar-width: thin;
			scrollbar-color: transparent transparent;
		}
		:global(.sel-vp:hover) {
			scrollbar-color: #d5dbe6 transparent;
		}
	}
	/* Rows touch the panel edges; a full-width, light separator sits between them. */
	:global(.sel-i) {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 10px;
		padding: 6px 12px;
		min-height: 32px;
		font-size: 14px;
		line-height: 1.4;
		color: var(--ink);
		cursor: pointer;
		outline: none;
		border-bottom: 1px solid #f1f3f7;
		transition: background-color 0.14s ease;
	}
	:global(.sel-i:last-child) {
		border-bottom: 0;
	}
	:global(.sel-i[data-highlighted]) {
		background: #f2f5fa;
	}
	:global(.sel-i[data-selected]) {
		font-weight: 600;
		color: var(--brand);
		background: #f3f7fe;
	}
	:global(.sel-i[data-selected][data-highlighted]) {
		background: #e9f0fc;
	}
	@keyframes sel-in {
		from {
			opacity: 0;
			transform: translateY(-6px) scale(0.98);
		}
	}
	@keyframes sel-out {
		to {
			opacity: 0;
			transform: translateY(-4px) scale(0.985);
		}
	}
	@media (prefers-reduced-motion: reduce) {
		:global(.sel-p[data-state]) {
			animation: none;
		}
	}
</style>
