/** The landed cost calculator state. All maths happens on the server: this only builds the request and keeps the answer. */
import { OFFLINE, readFail, type ApiFail } from './api';
import { activeFields, buildPayload, emptyState, mapFieldErrors, type Errors, type LandedState } from './landed';
import type { CalcInputs, CalcOptions, CalcResult } from './types';

export const PAUSE_MS = 400;

export class LandedCost {
	s = $state<LandedState>(emptyState());
	result = $state<CalcResult | null>(null);
	status = $state<'idle' | 'loading' | 'ready' | 'error'>('idle');
	failure = $state<ApiFail | null>(null);
	serverErrors = $state<Errors>({});
	/** Set when a saved estimate was opened: the first edit clears it and starts live calculation. */
	saved = $state<{ on: string; fx: string | null } | null>(null);
	touched = $state<Record<string, boolean>>({});
	/** The tint on changed rows: bumps each time a new answer arrives. */
	version = $state(0);
	pausedUntil = 0;

	private timer: ReturnType<typeof setTimeout> | undefined;
	private abort: AbortController | undefined;
	private lastKey = '';

	constructor(readonly options: CalcOptions, showIn = 'USD') {
		this.s = emptyState(showIn);
		this.s.showIn = showIn;
	}

	term = $derived.by(() => this.options.incoterms.find((t) => t.code === this.s.incoterm));
	active = $derived(activeFields(this.term));
	built = $derived(buildPayload(this.s, this.term));
	errors = $derived<Errors>({ ...this.built.errors, ...this.serverErrors });
	basis = $derived(this.result?.customs_value.basis ?? '');

	/** Any edit removes the "saved on" banner and the old server errors for that field. */
	edit() {
		this.saved = null;
		this.serverErrors = {};
	}
	setCurrency(code: string) {
		this.s.priceCurrency = code;
		this.s.freightCurrency = code;
		this.s.localCurrency = code;
		this.edit();
	}
	reset(showIn: string) {
		this.abort?.abort();
		clearTimeout(this.timer);
		this.s = emptyState(showIn);
		this.result = null;
		this.status = 'idle';
		this.failure = null;
		this.serverErrors = {};
		this.saved = null;
		this.touched = {};
		this.lastKey = '';
	}
	/** Opens a saved estimate: its inputs and its saved result are shown at once. */
	open(inputs: LandedState, result: CalcResult, on: string, fx: string | null) {
		this.abort?.abort();
		clearTimeout(this.timer);
		this.s = inputs;
		this.result = result;
		this.status = 'ready';
		this.saved = { on, fx };
		this.lastKey = JSON.stringify(this.built.payload);
	}

	/** Called whenever the payload may have changed. Waits, cancels the older request, keeps the old answer on screen. */
	schedule(payload: CalcInputs | null) {
		clearTimeout(this.timer);
		const key = JSON.stringify(payload);
		if (!payload) {
			this.abort?.abort();
			if (this.status === 'loading') this.status = this.result ? 'ready' : 'idle';
			return;
		}
		if (key === this.lastKey) return;
		if (Date.now() < this.pausedUntil) return;
		this.status = 'loading';
		this.timer = setTimeout(() => void this.run(payload, key), PAUSE_MS);
	}

	retry() {
		this.lastKey = '';
		this.pausedUntil = 0;
		const p = this.built.payload;
		if (p) void this.run(p, JSON.stringify(p));
	}

	private async run(payload: CalcInputs, key: string) {
		this.abort?.abort();
		const ctl = new AbortController();
		this.abort = ctl;
		this.status = 'loading';
		this.failure = null;
		try {
			const res = await fetch('/api/v1/public/tools/landed-cost/calculate', {
				method: 'POST',
				headers: { origin: location.origin, 'content-type': 'application/json' },
				body: JSON.stringify(payload),
				signal: ctl.signal
			});
			if (!res.ok) throw await readFail(res);
			const body = (await res.json()) as CalcResult;
			if (ctl.signal.aborted) return;
			this.result = body;
			this.lastKey = key;
			this.serverErrors = {};
			this.status = 'ready';
			this.version++;
		} catch (e) {
			if (ctl.signal.aborted || (e instanceof DOMException && e.name === 'AbortError')) return;
			const f = (e as ApiFail).code ? (e as ApiFail) : OFFLINE;
			this.failure = f;
			this.lastKey = key;
			this.status = 'error';
			this.serverErrors = mapFieldErrors(f.fields);
			if (f.code === 'RATES_REQUIRED') {
				this.serverErrors = { ...this.serverErrors, dutyPct: 'We have no rate for this code and country. Enter it yourself', taxPct: 'We have no rate for this code and country. Enter it yourself' };
			}
			if (f.code === 'HS_NOT_FOUND') this.serverErrors = { ...this.serverErrors, hsCode: 'This code is not in our list. Check the digits' };
			if (f.status === 429) this.pausedUntil = Date.now() + (f.retryAfter ?? 10) * 1000;
		}
	}

	destroy() {
		clearTimeout(this.timer);
		this.abort?.abort();
	}
}
