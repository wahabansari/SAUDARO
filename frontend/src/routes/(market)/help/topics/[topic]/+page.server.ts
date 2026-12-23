import { error } from '@sveltejs/kit';
import type { PageServerLoad } from './$types';
import { ref } from '$lib/server/m6';
import type { HelpTopic } from '$lib/m6/types';

export const load: PageServerLoad = async (ctx) => {
	const res = await ref<{ items: HelpTopic[] }>(ctx, '/help/topics');
	const topic = res.items.find((t) => t.slug === ctx.params.topic);
	if (!topic) error(404, 'Not found');
	return { topic, others: res.items.filter((t) => t.slug !== topic.slug) };
};
