/** Small, pure helpers for Module 6 text: safe links, search snippets, HS codes and date words. */

/** Only paths on this site and https addresses are drawn as links. Anything else is dropped. */
export function safeHref(href: unknown): string | null {
	if (typeof href !== 'string') return null;
	if (href.startsWith('/') && !href.startsWith('//')) return href;
	if (/^https:\/\/[^\s]+$/i.test(href)) return href;
	return null;
}

export interface SnippetPart { text: string; hit: boolean }
/** Splits a search snippet on the API markers `[[` and `]]`. The parts are drawn as text, never as HTML. */
export function splitSnippet(raw: string): SnippetPart[] {
	const parts: SnippetPart[] = [];
	let hit = false;
	for (const piece of raw.split(/(\[\[|\]\])/)) {
		if (piece === '[[') hit = true;
		else if (piece === ']]') hit = false;
		else if (piece) parts.push({ text: piece, hit });
	}
	return parts;
}

/** An HS code from the address or a field: six digits, with or without a dot. Anything else is ignored. */
export function parseHs(raw: string | null | undefined): string | null {
	if (!raw) return null;
	const digits = raw.replace(/[.\s]/g, '');
	return /^\d{6}$/.test(digits) ? digits : null;
}
/** 100630 shown as 1006.30. */
export function showHs(code: string): string {
	return /^\d{6}$/.test(code) ? `${code.slice(0, 4)}.${code.slice(4)}` : code;
}

/** A calendar day (YYYY-MM-DD) as words, in UTC so the user's time zone never shifts it. */
export function dayText(d: string | null | undefined): string {
	if (!d) return '';
	const [y, m, day] = d.slice(0, 10).split('-').map(Number);
	if (!y || !m || !day) return '';
	return new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' }).format(new Date(Date.UTC(y, m - 1, day)));
}

/** A number from the site settings in a sentence. When the settings are missing the text says "a few". */
export function daysText(n: number | null | undefined): string {
	return typeof n === 'number' && Number.isFinite(n) ? String(n) : 'a few';
}

/** Support contact values are drawn only when they match a strict pattern. */
export function whatsappLink(v: string | null | undefined): string | null {
	const digits = (v ?? '').replace(/[\s()-]/g, '').replace(/^\+/, '');
	return /^\d{8,15}$/.test(digits) ? `https://wa.me/${digits}` : null;
}
export function mailLink(v: string | null | undefined): string | null {
	return v && /^[^\s@<>"']+@[^\s@<>"']+\.[^\s@<>"']{2,}$/.test(v) ? `mailto:${v}` : null;
}
export function phoneLink(v: string | null | undefined): string | null {
	const t = (v ?? '').replace(/[\s()-]/g, '');
	return /^\+?\d{6,15}$/.test(t) ? `tel:${t}` : null;
}

/** The query values the contact page may prefill. Each one is checked like the form field and ignored if it fails. */
export function contactPrefill(params: URLSearchParams): { topic: string; ref: string; error: string } {
	const topics = ['account', 'rfq', 'order', 'payment', 'verification', 'invoice', 'bug', 'other'];
	const topic = params.get('topic') ?? '';
	const ref = params.get('ref') ?? '';
	const error = params.get('error') ?? '';
	return {
		topic: topics.includes(topic) ? topic : '',
		ref: /^[A-Za-z0-9 /_-]{1,40}$/.test(ref) ? ref : '',
		error: /^(req_[A-Za-z0-9]{4,32}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$/.test(error) ? error : ''
	};
}

/** Case-insensitive match for the glossary search. */
export function matchesTerm(t: { term: string; aliases: string[]; definition: string }, q: string): boolean {
	const n = q.trim().toLowerCase();
	if (!n) return true;
	return t.term.toLowerCase().includes(n) || t.aliases.some((a) => a.toLowerCase().includes(n)) || t.definition.toLowerCase().includes(n);
}

/** Puts numbers from the site settings into guide text. Placeholders look like {dispute_open_days}; a missing value reads "a few". */
export function fill(text: string, n: Partial<Record<string, number | null>> | undefined): string {
	return text.replace(/\{([a-z_]+)\}/g, (_m, key: string) => daysText(n?.[key]));
}

/** The API gives search paths of the form /help/{slug}; this site opens articles under /help/articles/{slug}. */
export function hitHref(path: string): string {
	if (path.startsWith('/help/')) return `/help/articles/${path.slice(6)}`;
	if (path.startsWith('/guides/glossary/')) return `/guides/glossary#term-${path.slice(17)}`;
	return path.startsWith('/') ? path : '/help';
}
