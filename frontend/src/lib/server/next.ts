/** Own routes a `next` value may point to. */
const ALLOWED = [
	/^\/account(\/(profile|company|notifications|security|team))?$/,
	/^\/$/,
	/^\/(board|rfqs|chats|negotiations|samples|notifications|seller\/rfqs|compare|catalog|stores)$/,
	/^\/sell(\/(store|products|certificates|verification|products\/new))?$/,
	/^\/(rfqs|chats|samples|sell\/products)\/[0-9a-f-]{36}(\/edit)?$/,
	/^\/(rfqs\/new|samples\/new|board\/RFQ-\d{4}-\d{5})$/
];

/** Accepts only a plain own path. Anything else becomes the default landing page. */
export function safeNext(value: string | null | undefined, fallback = '/account/profile'): string {
	if (!value || !value.startsWith('/') || value.startsWith('//')) return fallback;
	if (value.includes('\\') || value.includes('://') || /[\u0000-\u001f]/.test(value)) return fallback;
	const path = value.split(/[?#]/)[0];
	return ALLOWED.some((re) => re.test(path)) ? value : fallback;
}
