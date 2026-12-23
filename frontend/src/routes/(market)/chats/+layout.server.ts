import type { LayoutServerLoad } from './$types';
import { requireSignedIn, mine } from '$lib/server/guard';
import type { ThreadPage } from '$lib/chat/types';

const TABS = ['all', 'unread', 'offers', 'orders'] as const;

export const load: LayoutServerLoad = async (ctx) => {
	requireSignedIn(ctx);
	const raw = ctx.url.searchParams.get('tab') ?? 'all';
	const tab = (TABS as readonly string[]).includes(raw) ? raw : 'all';
	const q = (ctx.url.searchParams.get('q') ?? '').slice(0, 80);
	const qs = new URLSearchParams({ tab });
	if (q.trim().length >= 2) qs.set('q', q.trim());
	const threads = await mine<ThreadPage>(ctx, `/v1/threads?${qs}`);
	return { threads, tab, q };
};
