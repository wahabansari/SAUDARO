/** Shapes returned by the public marketplace API (see docs/architecture-module2.md). */
export interface ImageUrls { large: string; medium: string; thumb: string }
export interface NamedSlug { slug: string; name: string }
export interface CardStore { slug: string; name: string; country: string; level: number }
export interface Moq { qty: string; unit: string }
export interface Price { currency: string; min: string | null; max: string | null; negotiable: boolean; on_request: boolean; unit: string | null }
export interface ProductCardData {
	id: string; slug: string; title: string; image: ImageUrls | null; category: NamedSlug; store: CardStore;
	moq: Moq | null; lead_time_days: number[] | null; incoterm: string | null; loading_port: string | null; price: Price;
}
export interface Facets {
	category: Array<{ slug: string; name: string; count: number }>;
	origin: Array<{ value: string; count: number }>;
	incoterm: Array<{ value: string; count: number }>;
	level: Array<{ value: number; count: number }>;
	cert: Array<{ value: string; count: number; name?: string }>;
	samples: number; negotiable: number; lc: number;
}
export interface ProductPage { items: ProductCardData[]; facets: Facets | null; next_cursor: string | null; sign_in_for_more: boolean }
export interface CategoryNode { slug: string; name: string; product_count: number; children: CategoryNode[] }
export interface MarketSummary {
	products: number; price_usd: [string | null, string | null]; moq: { unit: string | null; low: string | null; high: string | null } | null;
	ports: string[]; lead_time_days: [number | null, number | null]; verified_exporters: number;
}
export interface CategoryDetail { slug: string; name: string; parent: NamedSlug | null; children: CategoryNode[]; market_summary: MarketSummary | null }
export interface HomeData { featured: ProductCardData[]; categories: CategoryNode[]; totals: Record<string, number | null> }
export interface Tier { min_qty: number; max_qty: number | null; unit_price: string }
export interface Trade {
	moq: Moq | null; incoterms: string[]; port: string | null; hs_code: string | null; lead_time_days: number[] | null;
	packing: string | null; origin_country: string | null; samples_available: boolean; accepts_lc: boolean;
}
export interface DocumentRow { id: string; kind: string; valid_to: string | null; access: string; locked: boolean; checked_by_staff: boolean }
export interface ProductDetail {
	id: string; slug: string; title: string; summary: string | null; description: string | null; category: NamedSlug; price: Price;
	tiers: Tier[]; tiers_locked: boolean; trade: Trade; specs: Array<{ label: string; value: string }>; images: ImageUrls[];
	certifications: Array<{ code: string; name: string; verified: boolean }>; documents: DocumentRow[];
	faq: Array<{ question: string; answer: string }>; rating: { avg: string | null; count: number }; store: CardStore; related: ProductCardData[];
}
export interface StoreCardData {
	slug: string; name: string; city: string | null; country: string; main_products: string | null; level: number;
	years_on_saudaro: number; response_rate: string | null; on_time_rate: string | null; logo: string | null;
}
export interface StorePage { items: StoreCardData[]; next_cursor: string | null; sign_in_for_more: boolean }
export interface StoreStats {
	deals_completed: number | null; on_time_rate: string | null; response_rate: string | null; dispute_rate: string | null;
	repeat_buyer_rate: string | null; avg_reply_hours: string | null; rating_avg: string | null; rating_count: number | null; export_markets_count: number | null;
}
export interface StoreDetail {
	slug: string; name: string; city: string | null; country: string; about: string | null; main_products: string | null;
	logo: string | null; cover: string | null; level: number; verified_until: string | null; supplier_type: string | null;
	years_on_saudaro: number; year_established: number | null; employees_band: string | null; export_markets: string[];
	certificates: Array<{ code: string; name: string; valid_to: string; checked: boolean }>; stats: StoreStats; product_count: number; review_count: number;
}
export interface Review { author: string | null; country: string | null; month: string; rating: number; text: string | null }
export interface ReviewPage { breakdown: Record<string, number>; average: string | null; count: number; items: Review[]; next_cursor: string | null }
export interface Passport {
	passport_number: string; store: { slug: string; name: string; level: number; verified_until: string | null };
	counters: Record<string, number | string | null>; deals_per_month: Array<{ month: string; count: number }>;
	last_deals: Array<Record<string, unknown>>; category_ratings: Record<string, number | string | null>;
	verification_timeline: Array<Record<string, unknown>>; empty: boolean;
}
export interface VerificationLevels {
	levels: Array<{ level: number; name: string; meaning: string; renewal?: string }>;
	papers: Record<string, { required_level_2: string[]; optional_level_3: string[] }>; note: string;
}
