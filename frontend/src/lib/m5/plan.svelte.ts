/** The plan limit dialog: any action that the server refuses because of the plan opens it, and the form stays as it was. */
class PlanLimit {
	open = $state(false);
	code = $state('');
	message = $state('');
	extra = $state<Record<string, unknown>>({});
	show(code: string, message: string, extra: Record<string, unknown> = {}) {
		this.code = code;
		this.message = message;
		this.extra = extra;
		this.open = true;
	}
}
export const planLimit = new PlanLimit();
