import type { LayoutServerLoad } from './$types';

/** Link pages are open to everyone. They are never cached. */
export const load: LayoutServerLoad = ({ setHeaders }) => {
	setHeaders({ 'cache-control': 'no-store' });
	return {};
};
