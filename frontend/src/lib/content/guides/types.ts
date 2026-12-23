/** Typed guide text. The long explanations live here; numbers owned by the API are written as placeholders like {dispute_open_days}. */
export type GBlock =
	| { t: 'p'; text: string }
	| { t: 'ul'; items: string[] }
	| { t: 'ol'; items: string[] }
	| { t: 'table'; caption: string; head: string[]; rows: string[][] }
	| { t: 'steps'; steps: Array<{ title: string; text: string; you?: string; get?: string }> }
	| { t: 'call'; tone: 'info' | 'tip' | 'warning'; title?: string; text: string }
	| { t: 'cards'; items: Array<{ title: string; text: string }> }
	| { t: 'two'; left: { title: string; items: string[] }; right: { title: string; items: string[] } };

export interface GuideSection { id: string; title: string; blocks: GBlock[] }
export interface GuideDoc {
	slug: string;
	path: string;
	title: string;
	description: string;
	lead: string;
	sections: GuideSection[];
	more: Array<{ href: string; title: string; text: string }>;
	cta: { title: string; text: string; actions: Array<{ href: string; label: string; ghost?: boolean }> };
}
