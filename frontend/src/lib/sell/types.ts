export interface ImageUrls { large: string; medium: string; thumb: string }
export interface StoreSelf {
	exists: boolean; slug: string | null; display_name: string | null; status: string | null; country: string | null; city: string | null;
	about: string | null; main_products: string | null; export_markets: string[]; year_established: number | null; employees_band: string | null;
	logo: string | null; cover: string | null; level: number; product_limit: number; missing_to_publish: string[]; published_at: string | null;
}
export interface ProductRow { id: string; slug: string; title: string; status: string; image: ImageUrls | null; updated_at: string; view_count: number }
export interface ProductSelf {
	id: string; slug: string; title: string; status: string; category_slug: string | null; summary: string | null; description: string | null;
	moq: { qty: string; unit: string } | null; incoterms: string[]; loading_port: string | null; hs_code: string | null; lead_time_days: number[] | null;
	packing: string | null; price: { currency: string; min: string | null; max: string | null; negotiable: boolean; on_request: boolean };
	samples_available: boolean; accepts_lc: boolean; origin_country: string | null; certification_codes: string[];
	tiers: Array<{ min_qty: number; max_qty: number | null; unit_price: string }>; specs: Array<{ label: string; value: string }>;
	images: Array<{ id: string; urls: ImageUrls; width: number; height: number; sort_order: number; alt_text: string | null }>;
	documents: Array<{ id: string; kind: string; access: string; valid_to: string | null; original_name: string | null; checked_by_staff: boolean; status: string }>;
	published_at: string | null; view_count: number; updated_at: string;
}
export interface CertT { id: string; type: string; number: string; issuer: string; valid_from: string; valid_to: string; status: string; created_at: string }
export interface PaperT { id: string; kind: string; status: string; reject_reason: string | null; reject_note: string | null; original_name: string | null; created_at: string }
export interface VerificationT {
	level: number; verified_until: string | null; store_type: string;
	application: { id: string; target_level: number; status: string; submitted_at: string | null; decision_note: string | null; next_check_at: string | null; papers: PaperT[]; required: string[]; missing: string[] } | null;
}
export const PAPER_LABEL: Record<string, string> = {
	registration: 'Company registration', tax: 'Tax certificate', bank_letter: 'Bank letter', export_licence: 'Export licence',
	factory_audit: 'Factory audit report', supplier_contract: 'Supplier contract', warehouse_proof: 'Warehouse proof', import_licence: 'Import licence'
};
export const DOC_KINDS: Array<[string, string]> = [
	['invoice_sample', 'Sample invoice'], ['packing_list', 'Packing list'], ['certificate', 'Certificate'], ['origin', 'Certificate of origin'], ['lab_report', 'Lab report']
];
export const LEVEL_TEXT = ['', 'Level 1: email confirmed', 'Level 2: company papers checked', 'Level 3: audited and checked again each year'];
