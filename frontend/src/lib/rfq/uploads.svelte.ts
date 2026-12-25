/** Live state of every upload in flight, shown by UploadTray and read by forms that want their own bar. */
export interface ActiveUpload { id: number; name: string; percent: number; phase: 'sending' | 'processing' }

let next = 1;
export const uploads = $state<{ list: ActiveUpload[] }>({ list: [] });

export function startUpload(name: string): number {
	const id = next++;
	uploads.list = [...uploads.list, { id, name, percent: 0, phase: 'sending' }];
	return id;
}
export function progressUpload(id: number, percent: number): void {
	uploads.list = uploads.list.map((u) => (u.id === id ? { ...u, percent, phase: percent >= 100 ? 'processing' : 'sending' } : u));
}
export function endUpload(id: number): void {
	uploads.list = uploads.list.filter((u) => u.id !== id);
}
