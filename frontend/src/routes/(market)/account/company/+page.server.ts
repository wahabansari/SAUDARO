import type { PageServerLoad } from './$types';
import { mine } from '$lib/server/guard';
import type { CompanyT } from '$lib/account/types';

export const load: PageServerLoad = async (ctx) => ({ company: await mine<CompanyT>(ctx, '/v1/company').catch(() => null) });
