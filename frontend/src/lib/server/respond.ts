import { fail, type ActionFailure } from '@sveltejs/kit';
import { ApiError } from './api';

export interface FormFail {
	message: string;
	code?: string;
	retryAfter?: number | null;
	requestId?: string | null;
	fieldErrors?: Record<string, string>;
	email?: string;
	token?: string;
	expired?: boolean;
	done?: boolean;
}

type Extra = Pick<FormFail, 'email' | 'token' | 'expired' | 'done'>;

/** Turns an API failure into form data the page can show. Messages come from the API as written. */
/** API field names (snake_case) to the names the forms use. */
export type FieldMap = Record<string, string>;

export function failFrom(error: unknown, extra: Extra = {}, fieldMap: FieldMap = {}): ActionFailure<FormFail> {
	if (error instanceof ApiError) {
		const status = error.status >= 500 || error.code === 'UNAVAILABLE' ? 503 : error.status;
		return fail(status, {
			message: error.status >= 500 ? 'Something went wrong on our side. Please try again.' : error.message,
			code: error.code,
			retryAfter: error.retryAfter,
			requestId: error.requestId,
			fieldErrors: Object.fromEntries(
				Object.entries(error.fieldErrors).map(([k, v]) => [fieldMap[k] ?? k, v])
			),
			...extra
		});
	}
	throw error;
}

export function failInvalid(fieldErrors: Record<string, string>, extra: Extra = {}): ActionFailure<FormFail> {
	return fail(422, { message: 'Please fix the highlighted fields.', code: 'VALIDATION_FAILED', fieldErrors, ...extra });
}
