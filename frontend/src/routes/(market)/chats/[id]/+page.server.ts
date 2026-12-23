import type { PageServerLoad } from './$types';
import { error } from '@sveltejs/kit';
import { requireSignedIn, mine } from '$lib/server/guard';
import { ApiError } from '$lib/server/api';
import type { MessagePage, ThreadDetail } from '$lib/chat/types';

export const load: PageServerLoad = async (ctx) => {
	requireSignedIn(ctx);
	const id = ctx.params.id;
	if (!/^[0-9a-f-]{36}$/i.test(id)) error(404, 'Not found');
	try {
		const [thread, messages] = await Promise.all([
			mine<ThreadDetail>(ctx, `/v1/threads/${id}`),
			mine<MessagePage>(ctx, `/v1/threads/${id}/messages`)
		]);
		return { thread, messages };
	} catch (e) {
		if (e instanceof ApiError && e.status === 404) error(404, 'This conversation was not found.');
		throw e;
	}
};
