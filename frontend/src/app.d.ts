declare global {
	namespace App {
		interface Locals {
			requestId: string;
			signedIn: boolean;
		}
		interface PageState {
			step?: number;
		}
		interface Error {
			message: string;
			requestId?: string;
		}
	}
}
export {};
