/** Small browser-side state shared by the marketplace pages: sign-in gate, toasts, compare set, saved items, currency. */
import { browser } from '$app/environment';

const COMPARE_KEY = 'sd_compare';
const SAVED_KEY = 'sd_saved';
export const COMPARE_MAX = 4;
export const SAVED_MAX = 50;

function readList(key: string): string[] {
	if (!browser) return [];
	try {
		const v = JSON.parse(localStorage.getItem(key) ?? '[]');
		return Array.isArray(v) ? v.filter((x) => typeof x === 'string') : [];
	} catch {
		return [];
	}
}
const writeList = (key: string, list: string[]) => {
	try {
		localStorage.setItem(key, JSON.stringify(list));
	} catch {
		/* private mode: the list lives for this visit only */
	}
};

class Gate {
	open = $state(false);
	reason = $state('to continue');
	returnTo = $state('/');
	show(reason: string) {
		this.reason = reason;
		this.returnTo = browser ? location.pathname + location.search : '/';
		this.open = true;
	}
}
export const gate = new Gate();

class NextRelease {
	open = $state(false);
	what = $state('This');
	show(what: string) {
		this.what = what;
		this.open = true;
	}
}
export const nextRelease = new NextRelease();

class Toasts {
	items = $state<Array<{ id: number; text: string }>>([]);
	private n = 0;
	push(text: string, ms = 4000) {
		const id = ++this.n;
		this.items = [...this.items.slice(-2), { id, text }];
		setTimeout(() => (this.items = this.items.filter((t) => t.id !== id)), ms);
	}
}
export const toasts = new Toasts();

class Compare {
	slugs = $state<string[]>(readList(COMPARE_KEY));
	names = $state<Record<string, string>>({});
	open = $state(false);
	has = (slug: string) => this.slugs.includes(slug);
	toggle(slug: string, name: string) {
		if (this.has(slug)) this.remove(slug);
		else if (this.slugs.length >= COMPARE_MAX) toasts.push(`You can compare up to ${COMPARE_MAX}`);
		else {
			this.slugs = [...this.slugs, slug];
			this.names = { ...this.names, [slug]: name };
			writeList(COMPARE_KEY, this.slugs);
		}
	}
	remove(slug: string) {
		this.slugs = this.slugs.filter((s) => s !== slug);
		writeList(COMPARE_KEY, this.slugs);
	}
	clear() {
		this.slugs = [];
		writeList(COMPARE_KEY, []);
	}
}
export const compare = new Compare();

/** Saved products and stores. Guests are sent to the sign-in gate; signed-in users write to the server first. */
class Saved {
	products = $state<string[]>([]);
	stores = $state<string[]>([]);
	signedIn = false;
	loaded = false;
	async load(signedIn: boolean) {
		this.signedIn = signedIn;
		if (!signedIn || this.loaded || !browser) return;
		this.loaded = true;
		try {
			const [p, s] = await Promise.all([
				fetch('/api/v1/me/saved/products?limit=50').then((r) => (r.ok ? r.json() : { items: [] })),
				fetch('/api/v1/me/saved/stores?limit=50').then((r) => (r.ok ? r.json() : { items: [] }))
			]);
			this.products = (p.items as Array<{ id: string }>).map((x) => x.id);
			this.stores = (s.items as Array<{ slug: string }>).map((x) => x.slug);
		} catch {
			/* the hearts stay empty; saving still works */
		}
	}
	has = (kind: 'products' | 'stores', key: string) => this[kind].includes(key);
	async toggle(kind: 'products' | 'stores', key: string) {
		if (!this.signedIn) return gate.show(kind === 'products' ? 'to save this product' : 'to save this store');
		const was = this.has(kind, key);
		this[kind] = was ? this[kind].filter((k) => k !== key) : [...this[kind], key];
		try {
			const res = await fetch(`/api/v1/me/saved/${kind}/${key}`, {
				method: was ? 'DELETE' : 'PUT',
				headers: { origin: location.origin, 'content-type': 'application/json' },
				body: '{}'
			});
			if (!res.ok) throw new Error(String(res.status));
		} catch {
			this[kind] = was ? [...this[kind], key] : this[kind].filter((k) => k !== key);
			toasts.push('We could not save that. Please try again.');
		}
	}
}
export const saved = new Saved();

/** Display currency. Prices are always sorted and filtered by the server; this only changes what is shown. */
class Currency {
	code = $state('USD');
	rates = $state<Record<string, number>>({});
	/** The cookie is written only after the visitor accepted all cookies. A signed-in user also saves it on the account. */
	set(code: string, signedIn = false) {
		this.code = code;
		if (!browser) return;
		if (/(?:^|; )sd_consent=all/.test(document.cookie)) document.cookie = `sd_cur=${code}; path=/; max-age=31536000; samesite=lax`;
		if (signedIn) {
			void fetch('/api/v1/me/preferences', {
				method: 'PUT',
				headers: { origin: location.origin, 'content-type': 'application/json' },
				body: JSON.stringify({ display_currency: code })
			}).catch(() => undefined);
		}
	}
	convert(amount: number, from: string): { value: number; code: string; converted: boolean } {
		const to = this.code;
		const rf = from === 'USD' ? 1 : this.rates[from];
		const rt = to === 'USD' ? 1 : this.rates[to];
		if (from === to || !rf || !rt) return { value: amount, code: from, converted: false };
		return { value: (amount / rf) * rt, code: to, converted: true };
	}
}
export const currency = new Currency();
