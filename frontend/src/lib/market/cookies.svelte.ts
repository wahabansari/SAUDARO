import { browser } from '$app/environment';

export type CookieChoice = 'necessary' | 'all';
const NAME = 'sd_consent';

class Consent {
	choice = $state<CookieChoice | null>(null);
	shown = $state(false);
	init() {
		if (!browser) return;
		const m = document.cookie.match(new RegExp(`(?:^|; )${NAME}=(necessary|all)`));
		this.choice = (m?.[1] as CookieChoice | undefined) ?? null;
		this.shown = this.choice === null;
	}
	save(choice: CookieChoice, signedIn = false, version = 1) {
		document.cookie = `${NAME}=${choice}; path=/; max-age=31536000; samesite=lax`;
		this.choice = choice;
		this.shown = false;
		// "Only essential" also removes the saved currency cookie.
		if (choice === 'necessary') document.cookie = 'sd_cur=; path=/; max-age=0; samesite=lax';
		if (signedIn) {
			void fetch('/api/v1/me/consent', {
				method: 'PUT',
				headers: { origin: location.origin, 'content-type': 'application/json' },
				body: JSON.stringify({ version, choice: choice === 'all' ? 'all' : 'essential' })
			}).catch(() => undefined); // the cookie is the source for the page; a failure is silent
		}
	}
	reopen() {
		this.shown = true;
	}
}
export const cookies = new Consent();
