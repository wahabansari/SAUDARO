<script lang="ts">
	import { onMount } from 'svelte';
	import Crumbs from '$lib/ui/m6/Crumbs.svelte';
	import Faq from '$lib/ui/m6/Faq.svelte';
	import Meta from '$lib/ui/market/Meta.svelte';

	let { data } = $props();
	const TOPICS: Array<[string, string]> = [['buyers', 'Buyers'], ['sellers', 'Sellers'], ['payments', 'Payments'], ['shipping', 'Shipping and documents']];
	let active = $state('buyers');
	const by = (t: string) => (data.faqs ?? []).filter((f) => f.topic === t).map((f) => ({ q: f.question, a: f.answer }));
	const reply = $derived(data.site?.support.reply_time_text);

	onMount(() => {
		const io = new IntersectionObserver((es) => {
			const hit = es.filter((e) => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top)[0];
			if (hit) active = hit.target.id;
		}, { rootMargin: '-80px 0px -60% 0px' });
		for (const [id] of TOPICS) { const el = document.getElementById(id); if (el) io.observe(el); }
		const h = location.hash.slice(1);
		const el = TOPICS.some(([id]) => id === h) ? document.getElementById(h) : null;
		if (el) { el.scrollIntoView(); el.querySelector<HTMLElement>('h2')?.focus({ preventScroll: true }); el.querySelector('details')?.setAttribute('open', ''); }
		return () => io.disconnect();
	});
</script>

<Meta title="Frequently asked questions" description="Answers for buyers and sellers about verification, RFQs, payments, shipping and documents on Saudaro." />
<div class="wrap m6">
	<div class="ph">
	<Crumbs trail={[]} current="FAQs" />
	<h1>Frequently asked questions</h1>
	<p class="lead">Quick answers about buying, selling, payments and shipping.</p>
	</div>
	<div class="m6-faq">
		<aside>
			<nav aria-label="Topics">
				<ul>
					{#each TOPICS as [id, label] (id)}<li><a href="#{id}" aria-current={active === id ? 'true' : undefined}>{label}</a></li>{/each}
					<li><a href="/guides/glossary">Trade glossary</a></li>
				</ul>
			</nav>
		</aside>
		<div>
			{#if data.faqs === null}
				<p class="card" style="padding:20px">Questions are not available now. Please <a href="/faqs">try again</a> in a minute.</p>
			{:else}
				{#each TOPICS as [id, label] (id)}
					<section {id} aria-labelledby="{id}-h">
						<h2 id="{id}-h" tabindex="-1">{label}</h2>
						<Faq items={by(id)} group={id} />
					</section>
				{/each}
			{/if}
			<div class="card m6-cc" style="margin-top:12px">
				<div><h3>Did not find your answer?</h3><p class="muted" style="margin:4px 0 10px">{reply ?? 'Our team will help you.'}</p>
					<div style="display:flex;gap:8px;flex-wrap:wrap"><a class="btn btn-o" href="/help">Help centre</a><a class="btn btn-p" href="/contact">Contact support</a></div></div>
			</div>
		</div>
	</div>
</div>
