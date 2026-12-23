import type { PageServerLoad } from './$types';
import { requireSignedIn, mine } from '$lib/server/guard';
import type { SamplePage } from '$lib/chat/types';

const STATUSES = ['requested', 'accepted', 'declined', 'shipped', 'delivered', 'cancelled'];

export const load: PageServerLoad = async (ctx) => {
	requireSignedIn(ctx);
	const raw = ctx.url.searchParams.get('status') ?? '';
	const status = STATUSES.includes(raw) ? raw : '';
	return { list: await mine<SamplePage>(ctx, `/v1/samples${status ? `?status=${status}` : ''}`), status };
};
