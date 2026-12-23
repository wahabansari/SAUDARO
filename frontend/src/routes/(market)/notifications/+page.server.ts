import type { PageServerLoad } from './$types';
import { requireSignedIn, mine } from '$lib/server/guard';
import type { NotificationPage } from '$lib/chat/types';

export const load: PageServerLoad = async (ctx) => {
	requireSignedIn(ctx);
	const only = ctx.url.searchParams.get('unread') === '1';
	return { list: await mine<NotificationPage>(ctx, `/v1/notifications${only ? '?unread=true' : ''}`), only };
};
