<script lang="ts">
	import Callout from './Callout.svelte';
	import Sec from './Sec.svelte';
	import SimpleTable from './SimpleTable.svelte';
	import StepList from './StepList.svelte';
	import { fill } from '$lib/m6/text';
	import type { GuideSection } from '$lib/content/guides/types';
	import type { SiteConfig } from '$lib/m6/types';

	let { sections, site, start = 1 }: { sections: GuideSection[]; site: SiteConfig | null; start?: number } = $props();
	const f = (t: string) => fill(t, site?.numbers);
</script>

{#each sections as s, i (s.id)}
	<Sec id={s.id} n={start + i} title={s.title}>
		{#each s.blocks as b, j (j)}
			{#if b.t === 'p'}<p>{f(b.text)}</p>
			{:else if b.t === 'ul'}<ul>{#each b.items as it (it)}<li>{f(it)}</li>{/each}</ul>
			{:else if b.t === 'ol'}<ol>{#each b.items as it (it)}<li>{f(it)}</li>{/each}</ol>
			{:else if b.t === 'table'}<SimpleTable caption={b.caption} head={b.head} rows={b.rows.map((r) => r.map(f))} />
			{:else if b.t === 'steps'}<StepList steps={b.steps.map((x) => ({ ...x, text: f(x.text), you: x.you && f(x.you), get: x.get && f(x.get) }))} />
			{:else if b.t === 'call'}<Callout tone={b.tone} title={b.title}>{f(b.text)}</Callout>
			{:else if b.t === 'cards'}
				<div class="m6-grid two">{#each b.items as c (c.title)}<div class="m6-tile"><h3>{c.title}</h3><p>{f(c.text)}</p></div>{/each}</div>
			{:else if b.t === 'two'}
				<div class="m6-grid two">
					{#each [b.left, b.right] as col (col.title)}
						<div class="m6-tile"><h3>{col.title}</h3><ul style="padding-left:18px;display:flex;flex-direction:column;gap:4px">{#each col.items as it (it)}<li>{f(it)}</li>{/each}</ul></div>
					{/each}
				</div>
			{/if}
		{/each}
	</Sec>
{/each}
