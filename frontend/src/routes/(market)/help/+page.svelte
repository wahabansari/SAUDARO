<script lang="ts">
	import Crumbs from '$lib/ui/m6/Crumbs.svelte';
	import HelpSearch from '$lib/ui/m6/HelpSearch.svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	import { hitHref, mailLink, splitSnippet, whatsappLink } from '$lib/m6/text';

	let { data } = $props();
	const KIND: Record<string, string> = { article: 'Article', faq: 'FAQ', term: 'Term' };
	const topics = $derived((data.topics ?? []).filter((t) => !data.who || t.audience === 'both' || t.audience === data.who));
	const wa = $derived(whatsappLink(data.site?.support.whatsapp));
	const query = $derived(data.q || data.who);
</script>

<Meta title="Help centre" description="Guides and answers for buying, selling, payments, shipping, verification and disputes on Saudaro." noindex={!!query} />
<div class="wrap m6">
	<div class="ph">
	<Crumbs trail={[]} current="Help centre" />
	<div class="m6-hero">
		<h1>How can we help?</h1>
		<p class="lead">Search the help centre or pick a topic.</p>
		<div style="margin-top:16px;max-width:640px"><HelpSearch initial={data.q} /></div>
	</div>
	</div>

	{#if data.q}
		<section aria-labelledby="res-h">
			<h2 id="res-h">Results for "{data.q}"</h2>
			{#if data.found && data.found.length}
				<div class="m6-grid two">
					{#each data.found as h (h.path + h.title)}
						<a class="m6-tile" href={hitHref(h.path)}><span class="m6-pill" style="align-self:flex-start">{KIND[h.kind] ?? h.kind}</span><h3>{h.title}</h3><p>{#each splitSnippet(h.snippet) as p, i (i)}{#if p.hit}<mark>{p.text}</mark>{:else}{p.text}{/if}{/each}</p></a>
					{/each}
				</div>
			{:else}
				<p class="card" style="padding:20px">No results. Try fewer words or <a href="/contact">contact support</a>.</p>
			{/if}
		</section>
	{/if}

	<section aria-labelledby="start-h" style="margin-top:28px">
		<h2 id="start-h">Start here</h2>
		<div class="m6-grid two">
			<a class="m6-tile" href="/help?for=buyer"><h3>I want to buy</h3><p>RFQs, quotations, orders and payments.</p></a>
			<a class="m6-tile" href="/help?for=seller"><h3>I want to sell</h3><p>Your store, verification, quotations and invoices.</p></a>
		</div>
	</section>

	<section aria-labelledby="topics-h" style="margin-top:28px">
		<h2 id="topics-h">Topics</h2>
		{#if data.topics === null}
			<p class="card" style="padding:20px">Topics are not available now. Please <a href="/help">try again</a> in a minute.</p>
		{:else}
			<div class="m6-grid" data-sveltekit-preload-data="hover">
				{#each topics as t (t.slug)}
					<div class="m6-tile m6-topic">
						<h3><a href="/help/topics/{t.slug}">{t.title}</a></h3>
						<p>{t.blurb}</p>
						<ul>{#each t.articles.slice(0, 4) as a (a.slug)}<li><a href="/help/articles/{a.slug}">{a.title}</a></li>{/each}</ul>
						<a href="/help/topics/{t.slug}" style="font-size:14px;font-weight:600">All articles</a>
					</div>
				{/each}
			</div>
		{/if}
	</section>

	<section id="guides" aria-labelledby="g-h" style="margin-top:28px">
		<h2 id="g-h">Guides</h2>
		<div class="m6-grid four">
			<a class="m6-tile" href="/guides/incoterms"><h3>Incoterms</h3><p>Who pays for what.</p></a>
			<a class="m6-tile" href="/guides/shipping-customs"><h3>Shipping and customs</h3><p>From seller to buyer.</p></a>
			<a class="m6-tile" href="/guides/customs-documents"><h3>Customs documents</h3><p>The papers you need.</p></a>
			<a class="m6-tile" href="/guides/glossary"><h3>Trade glossary</h3><p>Words in plain language.</p></a>
		</div>
	</section>

	<div class="card m6-cc" style="margin-top:28px">
		<div>
			<h3>Still need help?</h3>
			<p class="muted" style="margin:4px 0 10px">{data.site?.support.reply_time_text ?? 'Contact our support team.'}</p>
			<div style="display:flex;gap:8px;flex-wrap:wrap">
				{#if wa}<a class="btn btn-o" href={wa} target="_blank" rel="noopener noreferrer">WhatsApp</a>{/if}
				{#if mailLink(data.site?.support.email) && !wa}<a class="btn btn-o" href={mailLink(data.site?.support.email)}>Email</a>{/if}
				<a class="btn btn-p" href="/contact">Contact support</a>
			</div>
		</div>
	</div>
</div>
