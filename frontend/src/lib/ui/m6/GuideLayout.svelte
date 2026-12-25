<script lang="ts">
	import Disclosure from '$lib/ui/Disclosure.svelte';
	import type { Snippet } from 'svelte';
	import { onMount } from 'svelte';
	import Crumbs from './Crumbs.svelte';
	import FeedbackBar from './FeedbackBar.svelte';
	import { dayText } from '$lib/m6/text';
	import type { SiteConfig } from '$lib/m6/types';

	interface Props {
		title: string;
		lead: string;
		current: string;
		sections: Array<{ id: string; title: string }>;
		site: SiteConfig | null;
		feedbackKey?: string;
		more?: Array<{ href: string; title: string; text: string }>;
		cta?: { title: string; text: string; actions: Array<{ href: string; label: string; ghost?: boolean }> };
		children: Snippet;
	}
	let { title, lead, current, sections, site, feedbackKey, more = [], cta, children }: Props = $props();
	let active = $state('');
	const reviewed = $derived(dayText(site?.guides_reviewed_on));

	onMount(() => {
		const els = sections.map((s) => document.getElementById(s.id)).filter((e): e is HTMLElement => !!e);
		const io = new IntersectionObserver(
			(entries) => {
				const seen = entries.filter((e) => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top)[0];
				if (seen) active = seen.target.id;
			},
			{ rootMargin: '-80px 0px -60% 0px' }
		);
		els.forEach((e) => io.observe(e));
		return () => io.disconnect();
	});
	function jump(e: MouseEvent, id: string) {
		const el = document.getElementById(id);
		if (!el) return;
		e.preventDefault();
		const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
		el.scrollIntoView({ behavior: calm ? 'auto' : 'smooth', block: 'start' });
		history.replaceState(null, '', `#${id}`);
		el.querySelector<HTMLElement>('h2')?.focus({ preventScroll: true });
	}
</script>

<div class="wrap m6">
	<div class="ph">
	<Crumbs trail={[['Guides', '/help#guides']]} {current} />
	<h1>{title}</h1>
	<p class="lead">{lead}</p>
	<p class="review">
		{#if reviewed}<span>Last reviewed {reviewed}</span>{/if}
		<span>A simplified guide, not legal or customs advice</span>
	</p>
	</div>

	<div class="m6-guide">
		<aside>
			<nav class="m6-toc" aria-label="On this page">
				<Disclosure open>
					{#snippet head()}On this page{/snippet}
					<ol>
						{#each sections as s (s.id)}
							<li><a href="#{s.id}" aria-current={active === s.id ? 'true' : undefined} onclick={(e) => jump(e, s.id)}>{s.title}</a></li>
						{/each}
					</ol>
				</Disclosure>
			</nav>
		</aside>
		<article>
			{@render children()}
			{#if feedbackKey}<FeedbackBar pageKey={feedbackKey} />{/if}
			{#if more.length}
				<h2 style="margin-top:36px;font-size:18px">Keep reading</h2>
				<div class="more">
					{#each more as m (m.href)}<a href={m.href}><b>{m.title}</b><span>{m.text}</span></a>{/each}
				</div>
			{/if}
			{#if cta}
				<div class="m6-cta">
					<div><h2>{cta.title}</h2><p>{cta.text}</p></div>
					<div class="acts">{#each cta.actions as a (a.href)}<a class="btn {a.ghost ? 'btn-o' : 'btn-p'}" href={a.href}>{a.label}</a>{/each}</div>
				</div>
			{/if}
		</article>
	</div>
</div>
