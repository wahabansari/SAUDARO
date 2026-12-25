/** A hint for the strength bar only. The real rules are length and the server's breach check. */
export function passwordScore(value: string): 0 | 1 | 2 | 3 | 4 {
	if (value.length < 12) return 0;
	let classes = 0;
	if (/[a-z]/.test(value)) classes++;
	if (/[A-Z]/.test(value)) classes++;
	if (/\d/.test(value)) classes++;
	if (/[^A-Za-z0-9]/.test(value)) classes++;
	if (/^(.)\1+$/.test(value)) return 1;
	const bonus = value.length >= 16 ? 1 : 0;
	return Math.min(4, Math.max(1, classes + bonus - 1)) as 1 | 2 | 3 | 4;
}

/** Weak (1) and Fair (2) passwords are allowed, but the person has to say so. Good and Strong need no question. */
export const needsConfirmation = (value: string): boolean => passwordScore(value) < 3;

const SETS = ['abcdefghijkmnpqrstuvwxyz', 'ABCDEFGHJKLMNPQRSTUVWXYZ', '23456789', '!@#$%^*-_=+?'];

/** A random number below `n`, without modulo bias. */
function below(n: number): number {
	const limit = Math.floor(0x100000000 / n) * n;
	const box = new Uint32Array(1);
	do crypto.getRandomValues(box);
	while (box[0] >= limit);
	return box[0] % n;
}

/** A strong password the person can accept: one character from each set, the rest mixed, then shuffled. */
export function suggestPassword(length = 18): string {
	const all = SETS.join('');
	const chars = SETS.map((s) => s[below(s.length)]);
	while (chars.length < length) chars.push(all[below(all.length)]);
	for (let i = chars.length - 1; i > 0; i--) {
		const j = below(i + 1);
		[chars[i], chars[j]] = [chars[j], chars[i]];
	}
	return chars.join('');
}
