/** The password check. An action that answers REAUTH_REQUIRED asks here; after a good password it runs again. */
class Reauth {
	open = $state(false);
	private retry: (() => Promise<unknown>) | null = null;
	ask(retry: () => Promise<unknown>) {
		this.retry = retry;
		this.open = true;
	}
	async done() {
		this.open = false;
		const run = this.retry;
		this.retry = null;
		if (run) await run();
	}
	cancel() {
		this.open = false;
		this.retry = null;
	}
}
export const reauth = new Reauth();
