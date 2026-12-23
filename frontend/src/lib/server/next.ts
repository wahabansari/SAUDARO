/** Own routes a `next` value may point to. */
const ALLOWED = [
	/^\/account(\/(profile|company|notifications|security|team))?$/,
	/^\/$/,
	/^\/(board|rfqs|chats|negotiations|samples|notifications|seller\/rfqs|compare|catalog|stores)$/,
	/^\/sell(\/(store|products|certificates|verification|products\/new))?$/,
	/^\/(rfqs|chats|samples|sell\/products)\/[0-9a-f-]{36}(\/edit)?$/,
	/^\/(rfqs\/new|samples\/new|board\/RFQ-\d{4}-\d{5})$/,
	// Modules 4 to 6: orders, invoices, disputes, plans, seller tools and the public tools (the calculator keeps ?hs=).
	/^\/account\/(payments|plan)$/,
	/^\/(orders|invoices|disputes)$/,
	/^\/invoices\/new$/,
	/^\/(orders|invoices|disputes)\/[0-9a-f-]{36}$/,
	/^\/orders\/[0-9a-f-]{36}\/(documents|payments|review|dispute\/new)$/,
	/^\/seller\/(bulk-upload|invite|share)$/,
	/^\/(pricing|contact|faqs|help)$/,
	/^\/tools\/(landed-cost|hs-code-finder)$/
];

/** Accepts only a plain own path. Anything else becomes the default landing page. */
export function safeNext(value: string | null | undefined, fallback = '/account/profile'): string {
	if (!value || !value.startsWith('/') || value.startsWith('//')) return fallback;
	if (value.includes('\\') || value.includes('://') || /[\u0000-\u001f]/.test(value)) return fallback;
	const path = value.split(/[?#]/)[0];
	return ALLOWED.some((re) => re.test(path)) ? value : fallback;
}
