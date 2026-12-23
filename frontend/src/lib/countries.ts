/** Countries offered at sign up: the main trading partners for the marketplace. */
export const COUNTRIES: Array<{ code: string; name: string }> = [
	['AE', 'United Arab Emirates'], ['AU', 'Australia'], ['BD', 'Bangladesh'], ['BR', 'Brazil'], ['CA', 'Canada'],
	['CN', 'China'], ['DE', 'Germany'], ['EG', 'Egypt'], ['ES', 'Spain'], ['FR', 'France'], ['GB', 'United Kingdom'],
	['ID', 'Indonesia'], ['IN', 'India'], ['IT', 'Italy'], ['JP', 'Japan'], ['KR', 'South Korea'], ['LK', 'Sri Lanka'],
	['MY', 'Malaysia'], ['NL', 'Netherlands'], ['NG', 'Nigeria'], ['PK', 'Pakistan'], ['PH', 'Philippines'],
	['SA', 'Saudi Arabia'], ['SG', 'Singapore'], ['TH', 'Thailand'], ['TR', 'Türkiye'], ['US', 'United States'],
	['VN', 'Vietnam'], ['ZA', 'South Africa']
].map(([code, name]) => ({ code, name }));
