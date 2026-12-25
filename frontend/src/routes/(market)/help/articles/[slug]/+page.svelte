<script lang="ts">
	import ArticleBlocks from '$lib/ui/m6/ArticleBlocks.svelte';
	import Crumbs from '$lib/ui/m6/Crumbs.svelte';
	import FeedbackBar from '$lib/ui/m6/FeedbackBar.svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	import { dayText } from '$lib/m6/text';
	let { data } = $props();
	const a = $derived(data.article);
</script>

<Meta title={a.title} description={a.summary} />
<div class="wrap m6">
	<Crumbs trail={[['Help centre', '/help'], ...(a.topic ? ([[a.topic.title, `/help/topics/${a.topic.slug}`]] as Array<[string, string]>) : [])]} current={a.title} />
	<div class="m6-2col">
		<div>
			<div class="ph">
			<h1>{a.title}</h1>
			</div>
			<p class="review">{#if a.topic}<span>{a.topic.title}</span>{/if}{#if a.reviewed_on}<span>Reviewed {dayText(a.reviewed_on)}</span>{/if}</p>
			<ArticleBlocks blocks={a.blocks} />
			<FeedbackBar pageKey="help:{a.slug}" />
		</div>
		<aside>
			{#if a.related.length}<h2 style="font-size:16px;margin-bottom:8px">Related articles</h2><ul style="list-style:none;padding:0;display:flex;flex-direction:column;gap:6px;margin-bottom:20px">{#each a.related as r (r.slug)}<li><a href="/help/articles/{r.slug}">{r.title}</a></li>{/each}</ul>{/if}
			<div class="card m6-cc"><div><b>Need more help?</b><p class="muted" style="margin:4px 0 8px">Our team can look at your case.</p><a class="btn btn-o btn-sm" href="/contact">Contact support</a></div></div>
		</aside>
	</div>
</div>
