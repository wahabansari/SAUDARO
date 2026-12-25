const short = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' });
const clock = new Intl.DateTimeFormat(undefined, { hour: '2-digit', minute: '2-digit' });

/** "14:05" today, "Mon 3" this week, "3 Jan" otherwise. */
export function relTime(iso: string): string {
	const d = new Date(iso);
	const now = new Date();
	if (d.toDateString() === now.toDateString()) return clock.format(d);
	return short.format(d);
}
export const clockTime = (iso: string): string => clock.format(new Date(iso));
export const dayLabel = (iso: string): string => {
	const d = new Date(iso);
	const now = new Date();
	if (d.toDateString() === now.toDateString()) return 'Today';
	const y = new Date(now.getTime() - 86_400_000);
	return d.toDateString() === y.toDateString() ? 'Yesterday' : short.format(d);
};
export const kb = (n: number): string => (n >= 1_000_000 ? `${(n / 1_000_000).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1000))} KB`);

/** Stable avatar colour (t-0 to t-5) from a name. */
export function tone(name: string): string {
	let h = 0;
	for (const ch of name) h = (h * 31 + ch.charCodeAt(0)) % 6;
	return `t-${h}`;
}

export const initials = (name: string): string =>
	name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]!.toUpperCase()).join('') || '?';
