<script lang="ts">
	import Meta from '$lib/ui/market/Meta.svelte';
	import PlanCards from '$lib/ui/m5/PlanCards.svelte';
	let { data } = $props();
</script>

<Meta title="Plans and pricing" description="Starter is free. Pro and Business add more listings, quotes, invoices and branding. Paid plans are bought by bank transfer." />
<div class="rq-page"><div class="wrap">
	<div class="od-head"><div><h1>Plans and pricing</h1><p>Starter is free. Pro and Business are paid by bank transfer, and we turn them on when the money arrives. No card is taken on this site.</p></div></div>
	{#if data.plans === null}
		<div class="card rq-empty"><h2>Plans are not available now</h2><p>Please try again in a minute.</p><a class="btn btn-o" href="/pricing">Try again</a></div>
	{:else}
		<PlanCards plans={data.plans} cta={{ href: '/account/plan', label: 'Choose plan' }} />
	{/if}
</div></div>
