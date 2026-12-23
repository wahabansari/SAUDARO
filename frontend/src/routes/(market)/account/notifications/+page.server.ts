import type { PageServerLoad } from './$types';
import { mine } from '$lib/server/guard';
import type { PrefT } from '$lib/account/types';

export const load: PageServerLoad = async (ctx) => ({ prefs: (await mine<{ preferences: PrefT[] }>(ctx, '/v1/me/notification-preferences')).preferences });
