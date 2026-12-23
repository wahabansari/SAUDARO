<script lang="ts">
	import Crumbs from '$lib/ui/m6/Crumbs.svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	let { data } = $props();
</script>

<Meta title={data.topic.title} description={data.topic.blurb} />
<div class="wrap m6">
	<Crumbs trail={[['Help centre', '/help']]} current={data.topic.title} />
	<h1>{data.topic.title}</h1>
	<p class="lead">{data.topic.blurb}</p>
	<div class="m6-2col" data-sveltekit-preload-data="hover">
		<div class="m6-grid two" style="grid-template-columns:1fr;margin:0">
			{#each data.topic.articles as a (a.slug)}<a class="m6-tile" href="/help/articles/{a.slug}"><h3>{a.title}</h3></a>{:else}<p class="card" style="padding:20px">No articles in this topic yet.</p>{/each}
		</div>
		<aside><nav aria-label="Other topics"><h2 style="font-size:16px;margin-bottom:8px">Other topics</h2><ul style="list-style:none;padding:0;display:flex;flex-direction:column;gap:6px">{#each data.others as t (t.slug)}<li><a href="/help/topics/{t.slug}">{t.title}</a></li>{/each}</ul></nav></aside>
	</div>
</div>
