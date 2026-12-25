import { mount, unmount } from 'svelte';
import SelectProxy from './SelectProxy.svelte';
import DateProxy from './DateProxy.svelte';

/**
 * Puts the site's own dropdown and date picker (Bits UI) in front of every `<select>` and `<input type="date">`.
 * The real element stays in the page, hidden, so bindings, labels, validation and form posts keep working.
 * Add `data-native` to an element to leave it alone.
 */
const SELECTOR = 'select:not([data-native]):not([multiple]), input[type="date"]:not([data-native])';
type Tracked = { host: HTMLElement; instance: Record<string, unknown> };
const tracked = new Map<Element, Tracked>();

function enhance(el: Element) {
	if (tracked.has(el)) return;
	const isDate = el instanceof HTMLInputElement;
	const host = document.createElement('span');
	host.className = 'np-host';
	host.style.display = 'contents';
	el.after(host);
	el.classList.add('np-hidden');
	el.setAttribute('data-np-hidden', '');
	el.setAttribute('tabindex', '-1');
	el.setAttribute('aria-hidden', 'true');
	const instance = isDate
		? mount(DateProxy, { target: host, props: { el } })
		: mount(SelectProxy, { target: host, props: { el: el as HTMLSelectElement } });
	tracked.set(el, { host, instance });
}

function sweep() {
	for (const [el, t] of tracked) {
		if (el.isConnected) continue;
		void unmount(t.instance);
		t.host.remove();
		tracked.delete(el);
	}
}

export function installNativeEnhancer(): () => void {
	const scan = (root: ParentNode) => root.querySelectorAll(SELECTOR).forEach(enhance);
	scan(document);
	const mo = new MutationObserver((records) => {
		let removed = false;
		for (const r of records) {
			r.addedNodes.forEach((n) => {
				if (!(n instanceof Element) || n.classList.contains('np-host')) return;
				if (n.matches(SELECTOR)) enhance(n);
				scan(n);
			});
			if (r.removedNodes.length) removed = true;
		}
		if (removed) sweep();
	});
	mo.observe(document.body, { childList: true, subtree: true });
	return () => {
		mo.disconnect();
		for (const [el, t] of tracked) {
			void unmount(t.instance);
			t.host.remove();
			el.classList.remove('np-hidden');
			el.removeAttribute('data-np-hidden');
		}
		tracked.clear();
	};
}
