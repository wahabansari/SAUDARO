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
