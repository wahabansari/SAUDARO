import { goto } from '$app/navigation';
import { call, describe } from '$lib/rfq/client';
import { toasts } from '$lib/market/state.svelte';

/** Opens (or reuses) the conversation about a product and goes to it. */
export async function chatAboutProduct(productId: string): Promise<void> {
	try {
		const t = await call<{ id: string }>('POST', 'threads', { product_id: productId });
		await goto(`/chats/${t.id}`);
	} catch (e) {
		toasts.push(describe(e));
	}
}
