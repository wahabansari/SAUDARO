<script lang="ts">
	import Dialog from '$lib/ui/rfq/Dialog.svelte';
	import { planLimit } from '$lib/m5/plan.svelte';
	import Lock from 'phosphor-svelte/lib/Lock';

	const used = $derived(planLimit.extra.used as number | undefined);
	const limit = $derived(planLimit.extra.limit as number | undefined);
	const resets = $derived(planLimit.extra.resets_on as string | undefined);
	const feature = $derived(planLimit.extra.feature as string | undefined);
</script>

<Dialog bind:open={planLimit.open} title={planLimit.code === 'PLAN_FEATURE' ? 'Not part of your plan' : 'Plan limit reached'}>
	<div class="body">
		<p class="row g8" style="align-items:flex-start"><Lock size={20} weight="duotone" aria-hidden="true" /><span>{planLimit.message}</span></p>
		{#if used !== undefined && limit !== undefined}<p><b>{used} of {limit} used.</b>{#if resets} The count starts again on {resets}.{/if}</p>{/if}
		{#if feature}<p class="od-note">Needed: {feature.replace(/_/g, ' ')}.</p>{/if}
		<p class="od-note">Plans are paid by bank transfer to Saudaro. We switch your plan on after we receive it. Nothing you typed is lost.</p>
	</div>
	<footer>
		<button type="button" class="btn btn-o" onclick={() => (planLimit.open = false)}>Close</button>
		<a class="btn btn-p" href="/account/plan" onclick={() => (planLimit.open = false)}>See plans and request one</a>
	</footer>
</Dialog>
