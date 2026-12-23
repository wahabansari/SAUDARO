/** Keeps a money input to digits and one dot: a comma becomes a dot, spaces go, at most 12 whole digits and `places` decimals. */
export function filterAmount(raw: string, places = 4): string {
	let s = raw.replace(',', '.').replace(/[^\d.]/g, '');
	const dot = s.indexOf('.');
	if (dot >= 0) s = s.slice(0, dot + 1) + s.slice(dot + 1).replace(/\./g, '');
	const [whole, frac] = s.split('.');
	const w = whole.slice(0, 12);
	return frac === undefined ? w : `${w}.${frac.slice(0, places)}`;
}
/** Percent input: up to 3 whole digits and 3 decimals. */
export function filterPercent(raw: string): string {
	const s = filterAmount(raw, 3);
	const [w, f] = s.split('.');
	return f === undefined ? w.slice(0, 3) : `${w.slice(0, 3)}.${f}`;
}
