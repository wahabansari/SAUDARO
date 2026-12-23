import type { PageServerLoad } from './$types';
import { soft } from '$lib/server/market';
import type { HomeData } from '$lib/market/types';

export const load: PageServerLoad = async (ctx) => ({ home: await soft<HomeData>(ctx, '/v1/home') });
