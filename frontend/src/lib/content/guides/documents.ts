import type { GuideDoc } from './types';

export const documents: GuideDoc = {
	slug: 'customs-documents',
	path: '/guides/customs-documents',
	title: 'Customs documents',
	description: 'The papers a cross-border shipment needs, what is inside a commercial invoice, and how to keep every detail matching so customs does not hold your goods.',
	lead: 'Customs works from paper. This guide lists the common documents, shows what a commercial invoice contains and explains why details must match.',
	sections: [
		{
			id: 's-1',
			title: 'Why documents matter',
			blocks: [
				{ t: 'p', text: 'Customs officers decide from the documents whether to release goods, which duty to charge and whether anything is restricted. Missing or mismatched papers are the most common reason a shipment is held at the port.' }
			]
		},
		{
			id: 's-2',
			title: 'Common shipping documents',
			blocks: [
				{
					t: 'table',
					caption: 'Common shipping documents',
					head: ['Document', 'Made by', 'What it shows'],
					rows: [
						['Commercial invoice', 'Seller', 'What was sold, to whom, at what price'],
						['Packing list', 'Seller', 'What is in each carton, with weights'],
						['Bill of lading or air waybill', 'Carrier', 'Proof the carrier has the goods, and the contract to carry them'],
						['Certificate of origin', 'Chamber of commerce or authority', 'Where the goods were made'],
						['Insurance certificate', 'Insurer', 'Cover for the goods in transit'],
						['Quality or inspection certificate', 'Inspector or lab', 'The goods match the agreed quality']
					]
				}
			]
		},
		{
			id: 's-3',
			title: 'Inside a commercial invoice',
			blocks: [
				{ t: 'p', text: 'A commercial invoice is the main paper customs reads. The numbers below are the parts to check. The sample is only an example.' },
				{
					t: 'table',
					caption: 'Sample commercial invoice fields (Sample)',
					head: ['No.', 'Field', 'What to check'],
					rows: [
						['1', 'Seller and buyer details', 'Legal names and addresses match the other papers'],
						['2', 'Invoice number and date', 'Unique, and not after the shipping date'],
						['3', 'Description of goods', 'Specific words, the same as the packing list'],
						['4', 'HS code', 'Six digits at least, matches the goods'],
						['5', 'Quantity and unit price', 'Quantity matches the packing list'],
						['6', 'Trade term and place', 'For example FOB Karachi'],
						['7', 'Total amount and currency', 'Equals quantity times price, in the agreed currency']
					]
				}
			]
		},
		{
			id: 's-4',
			title: 'Match every detail',
			blocks: [
				{
					t: 'two',
					left: { title: 'Why shipments get held', items: ['Names or addresses differ between papers', 'Quantities or weights do not match', 'The goods description is too vague', 'The HS code does not fit the goods', 'A required certificate is missing'] },
					right: { title: 'How to avoid it', items: ['Make every paper from one master record', 'Check names letter by letter', 'Use the same product words everywhere', 'Confirm the HS code with your customs agent', 'Ask the destination agent which papers are needed before shipping'] }
				}
			]
		},
		{
			id: 's-5',
			title: 'Country notes',
			blocks: [
				{
					t: 'table',
					caption: 'Examples of what some countries ask for',
					head: ['Destination', 'Often asked for'],
					rows: [
						['United Arab Emirates', 'Commercial invoice, packing list, bill of lading, certificate of origin for some goods'],
						['Saudi Arabia', 'The papers above, and product conformity papers for many goods'],
						['United Kingdom', 'Commercial invoice, packing list, transport document, origin proof for lower duty'],
						['United States', 'Commercial invoice, packing list, bill of lading, importer security filing']
					]
				},
				{ t: 'call', tone: 'warning', title: 'Rules change', text: 'Ask your customs agent for the current list. This is not legal advice.' }
			]
		}
	],
	more: [
		{ href: '/guides/shipping-customs', title: 'Shipping and customs', text: 'The journey from seller to buyer.' },
		{ href: '/guides/incoterms', title: 'Incoterms guide', text: 'Who pays for what.' },
		{ href: '/tools/hs-code-finder', title: 'HS code finder', text: 'Find the six digit code.' }
	],
	cta: {
		title: 'Documents for your order',
		text: 'Open an order to upload and accept its documents.',
		actions: [{ href: '/orders', label: 'Open order documents' }, { href: '/tools/hs-code-finder', label: 'Find an HS code', ghost: true }]
	}
};
