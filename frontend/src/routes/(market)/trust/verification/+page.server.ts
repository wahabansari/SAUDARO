import type { PageServerLoad } from './$types';
import { pub } from '$lib/server/market';
import type { VerificationLevels } from '$lib/market/types';

export const load: PageServerLoad = async (ctx) => ({ info: await pub<VerificationLevels>(ctx, '/v1/verification/levels') });
