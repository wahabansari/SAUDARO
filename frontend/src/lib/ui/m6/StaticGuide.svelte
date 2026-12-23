<script lang="ts">
	import GuideBody from './GuideBody.svelte';
	import GuideLayout from './GuideLayout.svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	import type { GuideDoc } from '$lib/content/guides/types';
	import type { SiteConfig } from '$lib/m6/types';

	let { doc, site }: { doc: GuideDoc; site: SiteConfig | null } = $props();
</script>

<Meta title={doc.title} description={doc.description} />
<GuideLayout
	title={doc.title}
	lead={doc.lead}
	current={doc.title}
	sections={doc.sections.map((s) => ({ id: s.id, title: s.title }))}
	{site}
	feedbackKey="guide:{doc.slug}"
	more={doc.more}
	cta={doc.cta}
>
	<GuideBody sections={doc.sections} {site} />
</GuideLayout>
