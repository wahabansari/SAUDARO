import type { PageServerLoad } from './$types';
import { soft } from '$lib/server/market';
import type { HomeData, StorePage } from '$lib/market/types';
import type { BoardPage } from '$lib/rfq/types';

// The three blocks load side by side and stream in, so the page shell and the loading animation appear straight away.
export const load: PageServerLoad = (ctx) => ({
	home: soft<HomeData>(ctx, '/v1/home'),
	board: soft<BoardPage>(ctx, '/v1/board'),
	stores: soft<StorePage>(ctx, '/v1/stores', { limit: '3', sort: 'rating' })
});
