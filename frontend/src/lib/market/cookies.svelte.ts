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
	save(choice: CookieChoice) {
		document.cookie = `${NAME}=${choice}; path=/; max-age=31536000; samesite=lax`;
		this.choice = choice;
		this.shown = false;
	}
	reopen() {
		this.shown = true;
	}
}
export const cookies = new Consent();
