/** Moves a notice into the single top-right stack, creating it on first use. */
export function stack(node: HTMLElement) {
	let box = document.getElementById('alert-stack');
	if (!box) {
		box = document.createElement('div');
		box.id = 'alert-stack';
		document.body.append(box);
	}
	box.append(node);
	return { destroy: () => node.remove() };
}

export type NoticeKind = 'error' | 'success' | 'info' | 'warning';
export const NOTICE_TITLE: Record<NoticeKind, string> = { error: 'Something went wrong', success: 'Done', info: 'Good to know', warning: 'Please check' };
export const kindOf = (text: string): NoticeKind => (/could not|can't|cannot|error|failed|wrong|invalid|not sent|try again/i.test(text) ? 'error' : 'success');
