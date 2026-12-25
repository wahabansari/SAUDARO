<script lang="ts">
	import Copy from 'phosphor-svelte/lib/Copy';
	import Check from 'phosphor-svelte/lib/Check';

	let { label, value, multiline = false }: { label: string; value: string; multiline?: boolean } = $props();
	let done = $state(false);
	let manual = $state(false);
	let box = $state<HTMLInputElement | HTMLTextAreaElement>();
	const id = $props.id();
	async function copy() {
		try {
			await navigator.clipboard.writeText(value);
			done = true;
			setTimeout(() => (done = false), 1500);
		} catch {
			manual = true;
			setTimeout(() => box?.select(), 0);
		}
	}
</script>

<div class="fld">
	<label class="lbl" for={id}>{label}</label>
	<div class="sh-copy">
		<div class="inp" class:ta={multiline}>
			{#if multiline}<textarea {id} bind:this={box} readonly rows="3">{value}</textarea>{:else}<input {id} bind:this={box} readonly {value} />{/if}
		</div>
		<button type="button" class="btn btn-o" onclick={copy} aria-label="Copy {label.toLowerCase()}">{#if done}<Check size={16} aria-hidden="true" weight="duotone" /> Copied{:else}<Copy size={16} aria-hidden="true" weight="duotone" /> Copy{/if}</button>
	</div>
	<div aria-live="polite" class="sr-only">{done ? 'Copied' : ''}</div>
	{#if manual}<p class="od-note">Your browser blocked copying. The text is selected: press Ctrl+C.</p>{/if}
</div>
