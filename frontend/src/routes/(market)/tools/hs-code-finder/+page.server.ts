import type { PageServerLoad } from './$types';
import { refSoft, ref } from '$lib/server/m6';
import { parseHs } from '$lib/m6/text';
import type { HsDetail, HsGroup, HsSearch, TariffCountry } from '$lib/m6/types';

export const load: PageServerLoad = async (ctx) => {
	const sp = ctx.url.searchParams;
	const q = (sp.get('q') ?? '').trim().slice(0, 80);
	const group = /^[a-z0-9-]{2,40}$/.test(sp.get('group') ?? '') ? sp.get('group')! : '';
	const code = parseHs(sp.get('code'));
	const [groups, countries] = await Promise.all([
		refSoft<{ items: HsGroup[] }>(ctx, '/hs/groups'),
		refSoft<{ items: TariffCountry[] }>(ctx, '/tariffs/countries')
	]);
	const list = countries?.items ?? [];
	const asked = sp.get('country') ?? '';
	const country = list.some((c) => c.country === asked) ? asked : (list[0]?.country ?? '');
	const search = q.length >= 2 || group ? await refSoft<HsSearch>(ctx, '/hs/search', { q: q.length >= 2 ? q : undefined, group: group || undefined, country: country || undefined, limit: '12' }) : null;
	let detail: HsDetail | null = null;
	let missing = false;
	if (code) {
		try {
			detail = await ref<HsDetail>(ctx, `/hs/${code}`, { country: country || undefined });
		} catch (e) {
			if ((e as { status?: number }).status === 404) missing = true;
		}
	}
	return {
		q, group, country, code: detail?.code ?? null, detail, missing,
		groups: groups?.items ?? [], countries: list, search, searchFailed: (q.length >= 2 || !!group) && search === null,
		hasQuery: !!(sp.get('q') || sp.get('group') || sp.get('country') || sp.get('code'))
	};
};
