import { z } from 'zod';

export const TOPICS: Array<[string, string]> = [
	['account', 'Account'], ['rfq', 'RFQ'], ['order', 'Order'], ['payment', 'Payment'],
	['verification', 'Verification'], ['invoice', 'Invoice'], ['bug', 'Something is broken'], ['other', 'Other']
];
export const FILE_TYPES = ['application/pdf', 'image/png', 'image/jpeg', 'image/webp', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'text/plain', 'text/csv'];
export const MAX_FILES = 5;
export const MAX_FILE_BYTES = 10 * 1024 * 1024;
export const MAX_TOTAL_BYTES = 25 * 1024 * 1024;

export const ticketSchema = z.object({
	name: z.string().trim().min(2, 'Enter your name').max(80, 'Enter your name').refine((v) => !/[\r\n]/.test(v), 'Enter your name'),
	email: z.string().trim().max(254).regex(/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/, 'Enter a valid email address'),
	topic: z.enum(['account', 'rfq', 'order', 'payment', 'verification', 'invoice', 'bug', 'other'], { error: 'Choose a topic' }),
	linked_ref: z.string().trim().regex(/^[A-Za-z0-9 /_-]{1,40}$/, 'Use letters and numbers only').or(z.literal('')),
	message: z.string().trim().min(10, 'Write at least 10 characters').max(4000, 'Use up to 4,000 characters')
});

/** Checks one file for comfort only. The server decides. */
export function fileProblem(f: { type: string; size: number }, count: number, total: number): string | null {
	if (count >= MAX_FILES) return 'You can add up to 5 files';
	if (!FILE_TYPES.includes(f.type)) return 'This file type is not allowed';
	if (f.size > MAX_FILE_BYTES) return 'This file is larger than 10 MB';
	if (total + f.size > MAX_TOTAL_BYTES) return 'You can add up to 25 MB together';
	return null;
}

export const feedbackSchema = z.object({ comment: z.string().trim().min(1).max(500) });
export const estimateNameSchema = z.string().trim().min(1, 'Enter a name').max(80, 'Use up to 80 characters');
