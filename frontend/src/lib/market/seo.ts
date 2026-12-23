/** Builds the title, description and canonical tags for a public page. Text is escaped by Svelte, never injected as HTML. */
export interface Seo { title: string; description: string; canonical?: string; image?: string | null; noindex?: boolean }

export function seo(s: Seo): Seo {
	return { ...s, title: s.title.length > 60 ? `${s.title.slice(0, 57)}…` : s.title, description: s.description.slice(0, 155) };
}
