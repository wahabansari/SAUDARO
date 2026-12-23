/** One shared "confirm it is you" prompt. A request that fails with `mfa_required` opens it, then runs again. */
export const stepUp = $state({ open: false });
let waiting: Array<(ok: boolean) => void> = [];

export function requestStepUp(): Promise<boolean> {
	stepUp.open = true;
	return new Promise((resolve) => waiting.push(resolve));
}

export function finishStepUp(ok: boolean): void {
	stepUp.open = false;
	const done = waiting;
	waiting = [];
	for (const resolve of done) resolve(ok);
}
