export const SAMPLE_STATUS: Record<string, { label: string; tone: string }> = {
	requested: { label: 'Requested', tone: 'warn' },
	accepted: { label: 'Accepted', tone: 'ok' },
	declined: { label: 'Declined', tone: 'bad' },
	shipped: { label: 'Shipped', tone: 'ok' },
	delivered: { label: 'Delivered', tone: 'ok' },
	cancelled: { label: 'Cancelled', tone: '' }
};
export const COURIER: Record<string, string> = {
	store_arranges_buyer_pays: 'Store arranges, buyer pays',
	buyer_arranges: 'Buyer arranges the courier',
	store_pays: 'Store arranges and pays'
};
