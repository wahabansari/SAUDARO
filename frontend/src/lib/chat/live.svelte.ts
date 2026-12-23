/** The live connection: one EventSource per open tab, plus the header badge counts. */
import { browser } from '$app/environment';
import { call } from '$lib/rfq/client';
import type { UnreadT } from './types';

export type LiveEvent = { name: string; data: Record<string, unknown> };
type Handler = (e: LiveEvent) => void;
const EVENTS = ['message.new', 'thread.read', 'offer.updated', 'sample.updated', 'presence', 'typing', 'notification.new', 'order.updated', 'payment.updated', 'document.updated', 'dispute.updated', 'invoice.updated', 'invoice.sent'];
const BACKOFF = [1000, 2000, 5000, 10_000, 30_000];

class Live {
	unread = $state<UnreadT>({ notifications: 0, threads: 0, rfqs_awaiting: 0 });
	online = $state(false);
	private es: EventSource | null = null;
	private handlers = new Set<Handler>();
	private tries = 0;
	private timer: ReturnType<typeof setTimeout> | undefined;
	private wanted = false;
	private seenOpen = false;
	private badge: ReturnType<typeof setTimeout> | undefined;

	/** Handlers hear every event, plus `resync` after a gap (reconnect or sign-in refresh): reload what you show. */
	on(fn: Handler): () => void {
		this.handlers.add(fn);
		return () => this.handlers.delete(fn);
	}
	private emit(e: LiveEvent) {
		for (const h of this.handlers) {
			try {
				h(e);
			} catch {
				/* one broken screen must not stop the others */
			}
		}
	}

	async refreshUnread() {
		try {
			this.unread = await call<UnreadT>('GET', 'me/unread');
		} catch {
			/* the badges keep their last value */
		}
	}
	private soon() {
		clearTimeout(this.badge);
		this.badge = setTimeout(() => void this.refreshUnread(), 400);
	}

	start() {
		if (!browser || this.wanted) return;
		this.wanted = true;
		void this.refreshUnread();
		this.open();
		document.addEventListener('visibilitychange', this.visible);
	}
	stop() {
		this.wanted = false;
		clearTimeout(this.timer);
		this.es?.close();
		this.es = null;
		this.online = false;
		if (browser) document.removeEventListener('visibilitychange', this.visible);
	}
	private visible = () => {
		if (document.visibilityState === 'visible' && this.wanted && !this.es) this.open();
	};

	private open() {
		this.es?.close();
		const es = new EventSource('/api/stream');
		this.es = es;
		es.onopen = () => {
			this.online = true;
			this.tries = 0;
			if (this.seenOpen) {
				this.emit({ name: 'resync', data: {} });
				this.soon();
			}
			this.seenOpen = true;
		};
		for (const name of EVENTS) {
			es.addEventListener(name, (ev) => {
				let data: Record<string, unknown> = {};
				try {
					data = JSON.parse((ev as MessageEvent).data);
				} catch {
					/* an empty event still counts */
				}
				this.emit({ name, data });
				if (name === 'message.new' || name === 'offer.updated' || name === 'notification.new' || name === 'thread.read' || name === 'order.updated' || name === 'dispute.updated') this.soon();
			});
		}
		// The server ends a stream before the sign-in would expire. Open a fresh one right away.
		es.addEventListener('reauth', () => {
			es.close();
			this.es = null;
			this.seenOpen = true;
			if (this.wanted) this.open();
		});
		es.onerror = () => {
			this.online = false;
			// The browser retries by itself while the stream is "connecting". Once it gives up, we do.
			if (es.readyState === EventSource.CLOSED) {
				es.close();
				this.es = null;
				if (!this.wanted) return;
				const wait = BACKOFF[Math.min(this.tries++, BACKOFF.length - 1)];
				clearTimeout(this.timer);
				this.timer = setTimeout(() => this.wanted && this.open(), wait);
			}
		};
	}
}
export const live = new Live();
