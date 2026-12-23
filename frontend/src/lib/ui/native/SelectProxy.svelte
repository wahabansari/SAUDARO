<script lang="ts">
	import Select from '$lib/ui/Select.svelte';

	/**
	 * Themed face for a `<select>` that is already on the page. The real element stays in the DOM (hidden) so
	 * `bind:value`, `onchange`, labels and form posts keep working; this component shows and drives it.
	 */
	let { el }: { el: HTMLSelectElement } = $props();
	const EMPTY = '__empty__';
	let value = $state('');
	let options = $state<Array<[string, string]>>([]);
	let disabled = $state(false);
	let invalid = $state(false);
	let labelId = $state<string | undefined>(undefined);
	const inField = el.closest('.inp') !== null;
	const parentFlex = el.parentElement ? getComputedStyle(el.parentElement).display.includes('flex') : false;
	const big = el.classList.contains('m6-in');

	function sync() {
		const next: Array<[string, string]> = Array.from(el.options).map((o) => [o.value === '' ? EMPTY : o.value, (o.textContent ?? '').trim()]);
		if (JSON.stringify(next) !== JSON.stringify(options)) options = next;
		const v = el.value === '' ? EMPTY : el.value;
		if (v !== value) value = v;
		disabled = el.disabled;
		invalid = el.getAttribute('aria-invalid') === 'true' || el.classList.contains('bad') || !!el.closest('.bad');
		const lab = el.labels?.[0];
		if (lab && !lab.id) lab.id = `nl-${Math.random().toString(36).slice(2, 8)}`;
		labelId = lab?.id;
	}
	function pick(v: string) {
		el.value = v === EMPTY ? '' : v;
		value = v;
		el.dispatchEvent(new Event('input', { bubbles: true }));
		el.dispatchEvent(new Event('change', { bubbles: true }));
	}
	$effect(() => {
		sync();
		const mo = new MutationObserver(sync);
		mo.observe(el, { childList: true, subtree: true, attributes: true, characterData: true });
		// A bound value can change without an event, so look again a few times a second.
		const t = setInterval(sync, 250);
		const focus = () => host?.querySelector<HTMLElement>('button')?.focus();
		el.addEventListener('focus', focus);
		return () => {
			mo.disconnect();
			clearInterval(t);
			el.removeEventListener('focus', focus);
		};
	});
	let host: HTMLElement | undefined = $state();
	const label = $derived(el.getAttribute('aria-label') ?? 'Choose');
	const placeholder = $derived(options.find(([v]) => v === EMPTY)?.[1] ?? 'Select');
	const shown = $derived(options.filter(([v]) => v !== EMPTY || !el.querySelector('option[disabled][value=""]')));
</script>

<span bind:this={host} class="np-sel" class:np-flex={parentFlex && !inField}>
	<Select
		{value}
		options={shown}
		{label}
		labelledby={el.getAttribute('aria-label') ? undefined : labelId}
		{disabled}
		{invalid}
		bare={inField}
		anchor={inField ? (el.closest('.inp') as HTMLElement) : null}
		muted={value === EMPTY}
		size={big ? 'lg' : 'md'}
		{placeholder}
		onchange={pick}
	/>
</span>

<style>
	.np-sel {
		display: contents;
	}
</style>
