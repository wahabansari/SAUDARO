/** Keeps the wizard form in IndexedDB so a refresh, a crash or a dropped connection never loses it. */
const DB = 'saudaro-rfq';
const STORE = 'wizard';

function open(): Promise<IDBDatabase> {
	return new Promise((resolve, reject) => {
		const req = indexedDB.open(DB, 1);
		req.onupgradeneeded = () => req.result.createObjectStore(STORE);
		req.onsuccess = () => resolve(req.result);
		req.onerror = () => reject(req.error);
	});
}

export interface Backup<T> { saved_at: number; value: T }

export async function saveBackup<T>(key: string, value: T): Promise<void> {
	try {
		const db = await open();
		db.transaction(STORE, 'readwrite').objectStore(STORE).put({ saved_at: Date.now(), value }, key);
	} catch {
		// A private window may refuse storage. The server draft is still saved.
	}
}

export async function loadBackup<T>(key: string): Promise<Backup<T> | null> {
	try {
		const db = await open();
		return await new Promise((resolve) => {
			const req = db.transaction(STORE).objectStore(STORE).get(key);
			req.onsuccess = () => resolve((req.result as Backup<T> | undefined) ?? null);
			req.onerror = () => resolve(null);
		});
	} catch {
		return null;
	}
}

export async function clearBackup(key: string): Promise<void> {
	try {
		const db = await open();
		db.transaction(STORE, 'readwrite').objectStore(STORE).delete(key);
	} catch {
		// Nothing to clear.
	}
}
