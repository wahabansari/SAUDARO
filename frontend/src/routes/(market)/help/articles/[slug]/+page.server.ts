import type { PageServerLoad } from './$types';
import { ref } from '$lib/server/m6';
import type { HelpArticle } from '$lib/m6/types';

export const load: PageServerLoad = async (ctx) => ({ article: await ref<HelpArticle>(ctx, `/help/articles/${encodeURIComponent(ctx.params.slug)}`) });
