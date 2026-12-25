<script lang="ts">
	import { Switch } from 'bits-ui';

	/** An on/off switch (Bits UI): the knob slides. Use it for settings; keep checkboxes for choices and consent. */
	interface Props {
		checked?: boolean;
		/** Read by screen readers. Required, because the switch has no text of its own. */
		label: string;
		disabled?: boolean;
		name?: string;
		onchange?: (next: boolean) => void;
	}
	let { checked = $bindable(false), label, disabled = false, name, onchange }: Props = $props();
</script>

<!-- Controlled: the knob always shows `checked`. With `onchange` the page decides (it may refuse or undo); without it the bound value is set. -->
<Switch.Root
	bind:checked={() => checked, (next) => (onchange ? onchange(next) : (checked = next))}
	{disabled}
	{name}
	aria-label={label}
	class="sw"
>
	<Switch.Thumb class="sw-t" />
</Switch.Root>
