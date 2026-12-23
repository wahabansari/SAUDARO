/** Own routes a `next` value may point to. */
const ALLOWED = [/^\/account(\/(profile|company|notifications|security|team))?$/, /^\/$/];

/** Accepts only a plain own path. Anything else becomes the default landing page. */
export function safeNext(value: string | null | undefined, fallback = '/account/profile'): string {
	if (!value || !value.startsWith('/') || value.startsWith('//')) return fallback;
	if (value.includes('\\') || value.includes('://') || /[\u0000-\u001f]/.test(value)) return fallback;
	const path = value.split(/[?#]/)[0];
	return ALLOWED.some((re) => re.test(path)) ? value : fallback;
}
