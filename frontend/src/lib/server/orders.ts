import { error, redirect, type Cookies } from '@sveltejs/kit';
import { ApiError } from './api';
import { unavailable } from './market';
import { mine, requireSignedIn } from './guard';
import type { MeT, OrderPage, Role } from '$lib/orders/types';

interface Ctx {
	locals: App.Locals;
	cookies: Cookies;
	url: URL;
	params: Record<string, string>;
	setHeaders: (h: Record<string, string>) => void;
}
const UUID = /^[0-9a-f-]{36}$/i;
const NUMBER = /^ORD-\d{4}-\d{4,}$/;

/** Every Module 4 page is private: no cache, no indexing. */
export function privatePage(ctx: Pick<Ctx, 'setHeaders'>): void {
	try {
		ctx.setHeaders({ 'cache-control': 'private, no-store', 'x-robots-tag': 'noindex, nofollow' });
	} catch {
		// A parent layout (account, sell) already set cache-control, and a header can only be set once.
		ctx.setHeaders({ 'x-robots-tag': 'noindex, nofollow' });
	}
}

/** The order id from the address. An order number (ORD-2026-0192) is looked up and redirected to the id. */
export async function orderId(ctx: Ctx, tail = ''): Promise<string> {
	requireSignedIn(ctx);
	privatePage(ctx);
	const p = ctx.params.id;
	if (UUID.test(p)) return p;
	if (NUMBER.test(p)) {
		const found = await mine<OrderPage>(ctx, `/v1/orders?q=${encodeURIComponent(p)}&limit=5`);
		const hit = found.items.find((o) => o.number === p);
		if (hit) redirect(307, `/orders/${hit.id}${tail}`);
	}
	error(404, 'Not found');
}

export async function myRole(ctx: Ctx): Promise<Role> {
	try {
		return (await mine<MeT>(ctx, '/v1/me')).role;
	} catch {
		return null;
	}
}

/** Runs a read and turns a missing order into the standard not found page. */
export async function read<T>(ctx: Ctx, path: string): Promise<T> {
	try {
		return await mine<T>(ctx, path);
	} catch (e) {
		if (e instanceof ApiError && (e.status === 404 || e.status === 422)) error(404, 'We could not find that order.');
		unavailable(e);
		throw e;
	}
}
