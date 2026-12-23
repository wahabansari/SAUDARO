import type { GuideDoc } from './types';

export const howItWorks: GuideDoc = {
	slug: 'how-it-works',
	path: '/how-it-works',
	title: 'How Saudaro works',
	description: 'From first search to goods received: the five steps for importers and exporters, and how payment with proof and confirmation keeps both sides safe.',
	lead: 'Saudaro puts the whole deal in one thread: find a verified store, compare quotations, agree terms, pay with proof and follow the shipment.',
	sections: [
		{
			id: 's-1',
			title: 'For importers',
			blocks: [
				{
					t: 'steps',
					steps: [
						{ title: 'Search or post an RFQ', text: 'Browse listings or describe what you need in a request for quotation.', you: 'Describe the product, quantity and destination', get: 'Quotations from stores that match' },
						{ title: 'Compare quotations', text: 'Put prices, terms and store records side by side.', you: 'Ask questions in the thread', get: 'A clear comparison' },
						{ title: 'Agree the offer', text: 'Accept an offer to turn it into an order.', you: 'Accept the offer', get: 'An order with its terms written down' },
						{ title: 'Pay with proof', text: 'Pay by the method in the order and upload the proof. The seller confirms.', you: 'Pay and upload proof', get: 'A confirmed payment step' },
						{ title: 'Receive and confirm', text: 'Track production and shipping. Confirm when the goods arrive.', you: 'Check the goods', get: 'A closed order and a review' }
					]
				}
			]
		},
		{
			id: 's-2',
			title: 'For exporters',
			blocks: [
				{
					t: 'steps',
					steps: [
						{ title: 'Open a store', text: 'Create your company profile and list your products.', you: 'Add company details and products', get: 'A public store page' },
						{ title: 'Get verified', text: 'Upload documents. Staff review them in {verification_review_days_min} to {verification_review_days_max} working days.', you: 'Upload company papers', get: 'A verification badge' },
						{ title: 'Answer RFQs', text: 'Send quotations to buyers who match your products.', you: 'Quote with price and terms', get: 'Buyers who compare you' },
						{ title: 'Confirm payment and ship', text: 'Check the payment proof, then produce and ship.', you: 'Confirm payment, add shipment details', get: 'Documents attached to the order' },
						{ title: 'Invoice and get reviewed', text: 'Send invoices from the order and collect reviews.', you: 'Create the invoice', get: 'A deal passport that grows' }
					]
				}
			]
		},
		{
			id: 's-3',
			title: 'A timeline',
			blocks: [
				{
					t: 'table',
					caption: 'Example timeline of one order (Example)',
					head: ['Stage', 'Example duration'],
					rows: [['RFQ and quotations', '2 to 5 days'], ['Negotiation and order', '1 to 3 days'], ['Payment and production', '10 to 30 days'], ['Shipping', '5 to 40 days'], ['Delivery and confirmation', '2 to 7 days']]
				},
				{ t: 'p', text: 'These are examples. Real times depend on the product, route and season.' }
			]
		},
		{
			id: 's-4',
			title: 'Money and safety',
			blocks: [
				{
					t: 'cards',
					items: [
						{ title: 'Payment with proof and confirmation', text: 'Each payment step has proof from the payer and a confirmation from the receiver, both recorded on the order.' },
						{ title: 'Verified stores', text: 'A badge means documents were reviewed. It is not a guarantee.' },
						{ title: 'Documents in one place', text: 'Invoices, packing lists and certificates stay attached to the order.' },
						{ title: 'A way to raise problems', text: 'Open a dispute within {dispute_open_days} days if something goes wrong.' }
					]
				}
			]
		}
	],
	more: [
		{ href: '/trade-assurance', title: 'Trade assurance', text: 'What is covered and what is not.' },
		{ href: '/safety-disputes', title: 'Safety and disputes', text: 'Stay safe and solve problems.' },
		{ href: '/guides/incoterms', title: 'Incoterms guide', text: 'Understand trade terms.' }
	],
	cta: {
		title: 'Ready to start?',
		text: 'Post a request or open a store.',
		actions: [{ href: '/rfqs/new', label: 'Post an RFQ' }, { href: '/sell', label: 'Open a store', ghost: true }]
	}
};

export const tradeAssurance: GuideDoc = {
	slug: 'trade-assurance',
	path: '/trade-assurance',
	title: 'Trade assurance',
	description: 'What Saudaro records and checks on every order, what it does not do, and what happens if something goes wrong.',
	lead: 'Trade assurance is a set of steps that keep a deal clear for both sides. It records what was agreed and what was paid. It does not hold your money.',
	sections: [
		{
			id: 's-1',
			title: 'What is covered',
			blocks: [
				{
					t: 'cards',
					items: [
						{ title: 'Agreed terms on record', text: 'Price, quantity, trade term and dates are written into the order.' },
						{ title: 'Payment steps with proof', text: 'Every payment has proof from the payer and confirmation from the receiver.' },
						{ title: 'Documents and disputes', text: 'Order papers are kept together and a dispute follows a set process.' }
					]
				}
			]
		},
		{
			id: 's-2',
			title: 'Clear boundaries',
			blocks: [
				{
					t: 'table',
					caption: 'What Saudaro does and does not do',
					head: ['Saudaro does', 'Saudaro does not'],
					rows: [
						['Record the order terms and every step', 'Hold or move your money'],
						['Check company documents for verification', 'Guarantee a store or its goods'],
						['Run a dispute process with deadlines', 'Act as a court or a bank'],
						['Keep the evidence in one place', 'Give legal advice']
					]
				}
			]
		},
		{
			id: 's-3',
			title: 'How a payment step works',
			blocks: [
				{
					t: 'steps',
					steps: [
						{ title: 'The order sets the step', text: 'The order says how much is due, by when and how.' },
						{ title: 'The payer pays and uploads proof', text: 'A bank slip or a transfer receipt is attached.' },
						{ title: 'The receiver checks', text: 'The receiver confirms the money arrived, or says what is wrong.' },
						{ title: 'The result is recorded', text: 'Both sides follow the result. The next milestone opens or stays closed.' }
					]
				},
				{ t: 'call', tone: 'tip', title: 'Why this is safer', text: 'Nobody has to trust a message that says "I paid". The proof and the confirmation are on the order for both sides to see.' }
			]
		},
		{
			id: 's-4',
			title: 'If something goes wrong',
			blocks: [
				{
					t: 'steps',
					steps: [
						{ title: 'Talk first', text: 'Message the other side in the order thread.' },
						{ title: 'Open a dispute', text: 'Choose the reason and add evidence.' },
						{ title: 'The other side replies', text: 'They answer with their evidence within {dispute_reply_days} working days.' },
						{ title: 'Review', text: 'Staff review the case in {dispute_review_days} working days and propose a result.' }
					]
				},
				{ t: 'call', tone: 'warning', title: 'Act early', text: 'You can open a dispute up to {dispute_open_days} days after the event. Do not wait.' }
			]
		}
	],
	more: [
		{ href: '/safety-disputes', title: 'Safety and disputes', text: 'Tricks to watch for.' },
		{ href: '/trust/verification', title: 'How verification works', text: 'Levels and checks.' },
		{ href: '/how-it-works', title: 'How it works', text: 'The whole journey.' }
	],
	cta: { title: 'Find a verified store', text: 'Look for the badge and read the store record.', actions: [{ href: '/stores', label: 'Browse stores' }, { href: '/contact', label: 'Contact support', ghost: true }] }
};

export const safety: GuideDoc = {
	slug: 'safety-disputes',
	path: '/safety-disputes',
	title: 'Safety and disputes',
	description: 'Common tricks in cross-border trade, how to stay safe, red flags to watch for and how a dispute works on Saudaro.',
	lead: 'Most deals go well. These pages help you spot the ones that will not, and show what to do if a deal goes wrong.',
	sections: [
		{
			id: 's-1',
			title: 'Common tricks',
			blocks: [
				{
					t: 'cards',
					items: [
						{ title: 'Price too good to be true', text: 'A very low price is used to get a deposit. Compare with other quotations and check the store record.' },
						{ title: 'Changed bank details', text: 'A message says the bank account changed. Confirm inside the order, never by a link or a new chat.' },
						{ title: 'Fake documents', text: 'Papers that look real but are not. Check them against the order and the store verification.' },
						{ title: 'Moving off the platform', text: 'Pressure to pay or talk elsewhere removes your record and your protection.' }
					]
				}
			]
		},
		{
			id: 's-2',
			title: 'Check before you pay',
			blocks: [
				{ t: 'ul', items: ['The store is verified and its record matches what it says', 'The order shows the same terms you agreed', 'The bank details are the ones inside the order', 'You have asked for samples or inspection for a large first order'] },
				{ t: 'p', text: 'Red flags:' },
				{ t: 'ul', items: ['Pressure to pay today', 'Reluctance to give company papers', 'Different names on invoice and bank account', 'Requests to pay a private person'] },
				{ t: 'call', tone: 'warning', title: 'Never share', text: 'Do not send passwords, one time codes or full card numbers to anyone, including people who say they are from Saudaro.' }
			]
		},
		{
			id: 's-3',
			title: 'How a dispute works',
			blocks: [
				{
					t: 'steps',
					steps: [
						{ title: 'Open it on the order', text: 'You have {dispute_open_days} days from the event.' },
						{ title: 'Add evidence', text: 'Photos, documents, messages and inspection reports.' },
						{ title: 'The other side replies', text: 'They have {dispute_reply_days} working days to reply.' },
						{ title: 'Review and result', text: 'Staff review in {dispute_review_days} working days and propose a result.' }
					]
				},
				{
					t: 'table',
					caption: 'Evidence that helps',
					head: ['Problem', 'Evidence that helps'],
					rows: [['Goods damaged', 'Photos, packing list, carrier report'], ['Wrong quantity', 'Packing list, weight slips, count'], ['Quality differs', 'Samples, inspection report, specification'], ['Goods not shipped', 'Order terms, messages, tracking']]
				},
				{ t: 'call', tone: 'tip', title: 'Talk first', text: 'Many problems end with one clear message. Try that in the order thread before you open a dispute.' }
			]
		}
	],
	more: [
		{ href: '/trade-assurance', title: 'Trade assurance', text: 'What is recorded and checked.' },
		{ href: '/help', title: 'Help centre', text: 'Articles for every step.' },
		{ href: '/contact', title: 'Contact support', text: 'Report a problem.' }
	],
	cta: { title: 'Need to report something?', text: 'Contact support with your order number.', actions: [{ href: '/contact?topic=order', label: 'Contact support' }, { href: '/help/topics/disputes', label: 'Dispute help', ghost: true }] }
};
