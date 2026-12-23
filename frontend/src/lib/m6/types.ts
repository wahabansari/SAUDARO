/** Shapes of the Module 6 API answers. Money and rates are strings; every rate keeps its checked date. */

export interface SiteConfig {
	support: { whatsapp: string | null; email: string | null; phone: string | null; hours_text: string | null; reply_time_text: string | null };
	numbers: {
		dispute_open_days: number | null;
		dispute_reply_days: number | null;
		dispute_review_days: number | null;
		verification_review_days_min: number | null;
		verification_review_days_max: number | null;
	};
	editions: { incoterms: string | null; hs: string | null };
	incoterms_note: string | null;
	guides_reviewed_on: string | null;
	cookie_notice_version: number;
}

export interface Duty { country: string; pct: string; checked_on: string; note?: string }
export interface HsHit { code: string; description: string; plain_words: string | null; examples: string[]; group: string | null; duty: Duty | null }
export interface HsSearch { query: string; total: number; items: HsHit[] }
export interface HsGroup { slug: string; label: string; chapters: string[] }
export interface HsPart { level: 'chapter' | 'heading' | 'subheading'; code: string; title: string }
export interface HsDetail {
	code: string;
	parts: HsPart[];
	plain_words: string | null;
	examples: string[];
	duties: Duty[];
	documents: string[];
	checks: string[];
	edition: string | null;
	national_digits_note: string;
}
export interface TariffCountry { country: string; name: string; tax_label: string; tax_rate: string; basis: string; checked_on: string; source_url: string | null }

export type Stage = 'seller' | 'buyer';
export interface IncotermRow {
	code: string;
	name: string;
	edition: string;
	group: string;
	sea_only: boolean;
	summary: string;
	good_for: string;
	risk_passes: string;
	stages: Record<string, Stage>;
	rule: { freight_by: Stage; insurance_by: Stage; import_taxes_by: Stage; local_charges: boolean };
}
export interface Unit { code: string; label: string; kind: string; weight: boolean }
export interface ContainerType { code: string; label: string; payload_t: string }
export interface Port { unlocode: string; name: string; country: string; sea: boolean; air: boolean }
export interface CalcOptions {
	incoterms: IncotermRow[];
	units: Unit[];
	containers: ContainerType[];
	currencies: string[];
	countries: TariffCountry[];
	limits: { insurance_pct_max: number; duty_pct_max: number; tax_pct_max: number; default_insurance_pct: string };
}

export interface Fx { day: string; stale: boolean; rates: Record<string, string> }

export type LineKey = 'goods' | 'freight' | 'insurance' | 'duty' | 'tax' | 'local';
export interface CalcLine { key: LineKey; amount: string; rate_pct?: string; label?: string }
export type WarningCode = 'LINE_INCLUDED_IN_PRICE' | 'DUTY_OVERRIDDEN' | 'TAX_OVERRIDDEN' | 'FOB_BASIS_ESTIMATE' | 'RATES_STALE' | 'FX_STALE';
export interface CalcWarning { code: WarningCode | string; line?: string; country?: string; term?: string }
export interface CalcResult {
	currency: string;
	lines: CalcLine[];
	customs_value: { amount: string; basis: string };
	total: string;
	per_unit: string;
	markup_pct: string | null;
	containers: number | null;
	rates: { country: string | null; source: string | null; checked_on: string | null; stale: boolean } | null;
	fx: { day: string | null; converted: boolean; rates?: Record<string, string> };
	warnings: string[];
	request_id?: string;
}

export interface Money { amount: string; currency: string }
export interface CalcInputs {
	product_name?: string;
	hs_code?: string;
	quantity: string;
	unit: string;
	unit_price: Money;
	incoterm: string;
	origin_port?: string;
	destination_port?: string;
	destination_country?: string;
	container_type?: string;
	containers?: number;
	freight?: Money & { mode: 'total' | 'per_container' };
	insurance_pct?: string;
	local_charges?: Money;
	duty_pct?: string;
	tax_pct?: string;
	included_transport?: string;
	show_in: string;
}
export interface EstimateRow { id: string; name: string; created_at: string; total: string | null; currency: string | null; fx_day: string | null; tariff_checked_on: string | null }
export interface EstimateDetail extends EstimateRow { inputs: CalcInputs; result: CalcResult }

export interface Inline { type: 'text' | 'link'; text: string; strong?: boolean; em?: boolean; href?: string; external?: boolean }
export type Block =
	| { type: 'heading'; level: 2 | 3; inlines: Inline[] }
	| { type: 'paragraph'; inlines: Inline[] }
	| { type: 'list'; ordered: boolean; items: Inline[][] }
	| { type: 'callout'; tone: 'info' | 'tip' | 'warning'; inlines: Inline[] }
	| { type: 'table'; header: Inline[][]; rows: Inline[][][] };
export interface HelpArticle {
	slug: string;
	title: string;
	summary: string;
	blocks: Array<Block | { type: string }>;
	audience: string;
	reviewed_on: string | null;
	topic: { slug: string; title: string } | null;
	related: Array<{ slug: string; title: string }>;
}
export interface HelpTopic { slug: string; title: string; blurb: string; audience: 'buyer' | 'seller' | 'both'; articles: Array<{ slug: string; title: string; audience: string }> }
export interface HelpHit { kind: 'article' | 'faq' | 'term'; title: string; snippet: string; path: string }
export interface GlossaryTerm { slug: string; term: string; definition: string; aliases: string[]; related: string[] }
export interface Faq { id: number | string; topic: 'buyers' | 'sellers' | 'payments' | 'shipping'; question: string; answer: string }
