<script lang="ts">
	import { Popover, Calendar } from 'bits-ui';
	import { CalendarDate, type DateValue } from '@internationalized/date';
	import CalendarBlank from 'phosphor-svelte/lib/CalendarBlank';
	import CaretLeft from 'phosphor-svelte/lib/CaretLeft';
	import CaretRight from 'phosphor-svelte/lib/CaretRight';

	/** Themed face for `<input type="date">`; the real input stays hidden and keeps the YYYY-MM-DD value. */
	let { el }: { el: HTMLInputElement } = $props();
	let iso = $state('');
	let min = $state('');
	let max = $state('');
	let disabled = $state(false);
	let open = $state(false);
	const inField = el.closest('.inp') !== null;
	const parse = (s: string): CalendarDate | undefined => {
		const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
		return m ? new CalendarDate(Number(m[1]), Number(m[2]), Number(m[3])) : undefined;
	};
	const value = $derived(parse(iso));
	const text = $derived(value ? new Date(value.year, value.month - 1, value.day).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) : '');

	function sync() {
		if (el.value !== iso) iso = el.value;
		min = el.min;
		max = el.max;
		disabled = el.disabled;
	}
	function pick(v: DateValue | undefined) {
		const next = v ? `${String(v.year).padStart(4, '0')}-${String(v.month).padStart(2, '0')}-${String(v.day).padStart(2, '0')}` : '';
		el.value = next;
		iso = next;
		el.dispatchEvent(new Event('input', { bubbles: true }));
		el.dispatchEvent(new Event('change', { bubbles: true }));
		open = false;
	}
	$effect(() => {
		sync();
		const mo = new MutationObserver(sync);
		mo.observe(el, { attributes: true });
		const t = setInterval(sync, 250);
		return () => {
			mo.disconnect();
			clearInterval(t);
		};
	});
	const label = $derived(el.labels?.[0]?.textContent?.trim() || el.getAttribute('aria-label') || 'Date');
</script>

<span class="np-date">
	<Popover.Root bind:open>
		<Popover.Trigger {disabled} class="dp-t {inField ? 'bare' : ''}" aria-label="{label}{text ? `, ${text}` : ''}">
			<span class:dp-ph={!text}>{text || 'Select a date'}</span>
			<CalendarBlank size={16} aria-hidden="true" weight="duotone" />
		</Popover.Trigger>
		<Popover.Portal>
			<Popover.Content class="dp-pop" sideOffset={6} align="start" collisionPadding={12}>
				<Calendar.Root type="single" {value} onValueChange={pick} minValue={parse(min)} maxValue={parse(max)} fixedWeeks weekdayFormat="short">
					{#snippet children({ months, weekdays })}
						<Calendar.Header class="dp-h">
							<Calendar.PrevButton class="dp-nav" aria-label="Previous month"><CaretLeft size={14} weight="bold" /></Calendar.PrevButton>
							<Calendar.Heading class="dp-title" />
							<Calendar.NextButton class="dp-nav" aria-label="Next month"><CaretRight size={14} weight="bold" /></Calendar.NextButton>
						</Calendar.Header>
						{#each months as month (month.value.toString())}
							<Calendar.Grid class="dp-grid">
								<Calendar.GridHead>
									<Calendar.GridRow class="dp-row">{#each weekdays as d (d)}<Calendar.HeadCell class="dp-hc">{d.slice(0, 2)}</Calendar.HeadCell>{/each}</Calendar.GridRow>
								</Calendar.GridHead>
								<Calendar.GridBody>
									{#each month.weeks as week, i (i)}
										<Calendar.GridRow class="dp-row">
											{#each week as date (date.toString())}
												<Calendar.Cell {date} month={month.value} class="dp-cell"><Calendar.Day class="dp-day" /></Calendar.Cell>
											{/each}
										</Calendar.GridRow>
									{/each}
								</Calendar.GridBody>
							</Calendar.Grid>
						{/each}
					{/snippet}
				</Calendar.Root>
			</Popover.Content>
		</Popover.Portal>
	</Popover.Root>
</span>

<style>
	.np-date {
		display: contents;
	}
	:global(.dp-t) {
		display: inline-flex;
		align-items: center;
		justify-content: space-between;
		gap: 10px;
		width: 100%;
		height: 42px;
		padding: 0 14px;
		border: 1px solid var(--line2, #c2cad6);
		border-radius: 10px;
		background: #fff;
		color: var(--ink);
		font: 400 14px var(--font);
		cursor: pointer;
		text-align: left;
		transition: border-color 0.15s, box-shadow 0.2s, background-color 0.15s;
	}
	:global(.dp-t:hover) {
		border-color: #b9c7de;
	}
	:global(.dp-t[data-state='open']),
	:global(.dp-t:focus-visible) {
		outline: none;
		border-color: var(--brand);
		box-shadow: var(--focus-shadow);
	}
	:global(.inp .dp-t.bare) {
		height: 100%;
		padding: 0;
		border: 0;
		background: transparent;
		box-shadow: none;
		border-radius: 0;
	}
	:global(.dp-t:disabled) {
		opacity: 0.6;
		cursor: not-allowed;
	}
	.dp-ph {
		color: var(--placeholder, #94a0b4);
	}
	:global(.dp-pop) {
		z-index: 130;
		padding: 0 0 8px;
		overflow: hidden;
		background: #fff;
		border-radius: 8px;
		box-shadow: 0 0 0 1px rgba(11, 27, 58, 0.06), 0 10px 24px -10px rgba(11, 27, 58, 0.14);
		animation: dp-in 0.18s cubic-bezier(0.2, 0.8, 0.2, 1);
	}
	:global(.dp-h) {
		display: flex;
		align-items: center;
		justify-content: space-between;
		padding: 6px 8px;
		margin-bottom: 6px;
		background: #f6f8fb;
		border-bottom: 1px solid #f1f3f7;
	}
	:global(.dp-title) {
		font-size: 13.5px;
		font-weight: 600;
	}
	:global(.dp-nav) {
		display: grid;
		place-items: center;
		width: 26px;
		height: 26px;
		border: 0;
		border-radius: 6px;
		background: none;
		color: var(--ink2);
		cursor: pointer;
		transition: background-color 0.15s;
	}
	:global(.dp-nav:hover) {
		background: #f2f5fa;
	}
	:global(.dp-grid) {
		border-collapse: collapse;
		margin: 0 8px;
	}
	:global(.dp-hc) {
		width: 32px;
		padding: 4px 0;
		font-size: 11.5px;
		font-weight: 500;
		color: var(--muted);
		text-align: center;
	}
	:global(.dp-cell) {
		padding: 1px;
		text-align: center;
	}
	:global(.dp-day) {
		display: grid;
		place-items: center;
		width: 30px;
		height: 30px;
		border-radius: 6px;
		font-size: 13px;
		cursor: pointer;
		transition: background-color 0.12s, color 0.12s;
	}
	:global(.dp-day:hover) {
		background: #f2f5fa;
	}
	:global(.dp-day[data-today]) {
		font-weight: 700;
		color: var(--brand);
	}
	:global(.dp-day[data-outside-month]) {
		color: #b8c2d4;
	}
	:global(.dp-day[data-selected]) {
		background: var(--brand);
		color: #fff;
	}
	:global(.dp-day[data-disabled]),
	:global(.dp-day[data-unavailable]) {
		color: #cdd5e2;
		pointer-events: none;
	}
	@keyframes dp-in {
		from {
			opacity: 0;
			transform: translateY(-4px);
		}
	}
</style>
