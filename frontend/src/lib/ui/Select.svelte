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
	<Select.Trigger {id} class="group inline-flex min-w-0 cursor-pointer items-center justify-between gap-2.5 text-left text-sm font-normal text-ink outline-none transition-[border-color,box-shadow] duration-200 data-[disabled]:cursor-not-allowed data-[disabled]:opacity-60 {bare ? 'h-full min-h-0 w-full border-0 bg-transparent p-0' : 'border border-ant-border bg-white px-[11px] hover:border-brand focus-visible:border-brand focus-visible:shadow-ant-focus data-[state=open]:border-brand data-[state=open]:shadow-ant-focus'} {bare ? '' : pill ? 'rounded-full' : 'rounded-ant'} {bare ? '' : size === 'sm' ? 'h-8 text-[13px]' : size === 'lg' ? 'h-10 text-[15px]' : 'h-[38px]'} {fill ? 'w-full' : ''} {muted ? 'text-placeholder' : ''} {invalid ? 'border-bad' : ''}" aria-labelledby={labelledby} aria-invalid={invalid ? 'true' : undefined} aria-label={labelledby ? undefined : label} style={width ? `width:${width}` : undefined}>
		<span class="overflow-hidden text-ellipsis whitespace-nowrap">{current}</span>
		<CaretDown size={14} class="shrink-0 text-muted transition-transform duration-200 group-data-[state=open]:rotate-180" aria-hidden="true" />
	</Select.Trigger>
	<Select.Portal>
		<Select.Content class="sel-p z-[320] max-h-[min(240px,var(--bits-select-content-available-height))] min-w-[var(--bits-select-anchor-width)] origin-[var(--bits-select-content-transform-origin)] overflow-hidden rounded-ant bg-white p-1 shadow-ant-drop data-[state=closed]:animate-[ant-out_0.16s_forwards] data-[state=open]:animate-[ant-in_0.2s_cubic-bezier(0.23,1,0.32,1)]" sideOffset={4} align="start" customAnchor={anchor} collisionPadding={12}>
			<Select.Viewport class="sel-vp max-h-[min(240px,var(--bits-select-content-available-height))] overflow-y-auto">
				{#each options as [v, l] (v)}
					<Select.Item class="mb-0.5 flex min-h-8 cursor-pointer items-center justify-between gap-2.5 rounded px-3 py-[5px] text-sm leading-[22px] text-ink outline-none transition-colors duration-200 last:mb-0 data-[highlighted]:bg-ant-hover data-[selected]:bg-ant-selected data-[selected]:font-semibold" value={v} label={l}>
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

