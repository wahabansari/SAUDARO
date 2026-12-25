<script lang="ts">
	import StateMessage from '$lib/ui/StateMessage.svelte';
	import BookOpen from 'phosphor-svelte/lib/BookOpen';
	import Crumbs from '$lib/ui/m6/Crumbs.svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	let { data } = $props();
</script>

<Meta title={data.topic.title} description={data.topic.blurb} />
<div class="wrap m6">
	<div class="ph">
	<Crumbs trail={[['Help centre', '/help']]} current={data.topic.title} />
	<h1>{data.topic.title}</h1>
	<p class="lead">{data.topic.blurb}</p>
	</div>
	<div class="m6-2col" data-sveltekit-preload-data="hover">
		<div class="m6-grid two" style="grid-template-columns:1fr;margin:0">
			{#each data.topic.articles as a (a.slug)}<a class="m6-tile" href="/help/articles/{a.slug}"><h3>{a.title}</h3></a>{:else}<StateMessage icon={BookOpen} title="No articles in this topic yet" text="We are still writing guides for this topic. Contact support if you need help now." />{/each}
		</div>
		<aside><nav aria-label="Other topics"><h2 style="font-size:16px;margin-bottom:8px">Other topics</h2><ul style="list-style:none;padding:0;display:flex;flex-direction:column;gap:6px">{#each data.others as t (t.slug)}<li><a href="/help/topics/{t.slug}">{t.title}</a></li>{/each}</ul></nav></aside>
	</div>
</div>
