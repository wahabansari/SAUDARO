/**
 * One sliding underline for every tab bar (`.tabs`, `.stab`, `.od-tabs`), like the ink bar of Ant Design tabs.
 * The bar is a small element inside the strip. It moves to the open tab (the one with `.on`, `aria-current="page"` or
 * `aria-selected="true"`), so changing tabs slides the line instead of redrawing it. Pages need no change: the
 * strips are found here, also the ones that appear later. Only transform and opacity change, so it stays smooth.
 */
const HOSTS = '.tabs, .stab, .od-tabs';
const OPEN = '[aria-current="page"], [aria-selected="true"], a.on, button.on';
const REVERT_MS = 4000;

function place(host: HTMLElement, bar: HTMLElement, animate: boolean, target?: HTMLElement | null): void {
	const tab = target ?? host.querySelector<HTMLElement>(OPEN);
	if (!tab) {
		bar.style.opacity = '0';
		return;
	}
	const strip = host.getBoundingClientRect();
	const box = tab.getBoundingClientRect();
	const x = box.left - strip.left + host.scrollLeft - host.clientLeft;
	bar.style.transition = animate ? '' : 'none';
	bar.style.opacity = '1';
	bar.style.transform = `translateX(${x}px) scaleX(${box.width})`;
}

function attach(host: HTMLElement): void {
	if (host.querySelector(':scope > .ink')) return;
	const bar = document.createElement('span');
	bar.className = 'ink';
	bar.setAttribute('aria-hidden', 'true');
	host.classList.add('ink-host');
	if (getComputedStyle(host).position === 'static') host.style.position = 'relative';
	host.append(bar);

	let revert: ReturnType<typeof setTimeout> | undefined;
	const sync = (animate: boolean) => place(host, bar, animate);
	sync(false);

	// The open tab changed (class or aria), or tabs were added or removed.
	new MutationObserver(() => sync(true)).observe(host, {
		subtree: true,
		childList: true,
		attributes: true,
		attributeFilter: ['class', 'aria-current', 'aria-selected']
	});
	new ResizeObserver(() => sync(false)).observe(host);
	void document.fonts?.ready.then(() => sync(false));

	// Slide at the click, before the next page has loaded. If nothing changes, go back to the open tab.
	host.addEventListener('click', (e) => {
		const tab = (e.target as Element).closest<HTMLElement>('a, button');
		if (!tab || !host.contains(tab) || tab.classList.contains('btn') || tab.getAttribute('target') === '_blank') return;
		place(host, bar, true, tab);
		clearTimeout(revert);
		revert = setTimeout(() => sync(true), REVERT_MS);
	});
}

/** Starts the ink bars on the current page and on pages opened later. Returns a function that stops it. */
export function installInkbars(): () => void {
	const scan = (root: ParentNode) => {
		if (root instanceof HTMLElement && root.matches(HOSTS)) attach(root);
		root.querySelectorAll<HTMLElement>(HOSTS).forEach(attach);
	};
	scan(document);
	const watcher = new MutationObserver((records) => {
		for (const r of records) r.addedNodes.forEach((n) => n instanceof HTMLElement && scan(n));
	});
	watcher.observe(document.body, { childList: true, subtree: true });
	return () => watcher.disconnect();
}
