import type { GuideDoc } from './types';

export const shipping: GuideDoc = {
	slug: 'shipping-customs',
	path: '/guides/shipping-customs',
	title: 'Shipping and customs',
	description: 'How goods travel from the seller to the buyer: ways to ship, containers, the journey in eight steps, the costs you will see and what happens at customs.',
	lead: 'A plain guide to moving goods across a border: how to choose a way to ship, what a container holds, which costs appear and what customs checks.',
	sections: [
		{
			id: 's-1',
			title: 'Choosing how to ship',
			blocks: [
				{ t: 'p', text: 'Most goods travel by sea. Air is faster and costs more per kilo. Road and rail suit neighbouring countries.' },
				{
					t: 'table',
					caption: 'Ways to ship compared',
					head: ['Way', 'Good for', 'Speed', 'Cost per kilo'],
					rows: [
						['Sea', 'Heavy or bulky goods, full containers', 'Slow', 'Lowest'],
						['Air', 'Light, valuable or urgent goods, samples', 'Fast', 'Highest'],
						['Road', 'Neighbouring countries, door to door', 'Medium', 'Medium'],
						['Rail', 'Long land routes with a rail link', 'Medium', 'Low to medium']
					]
				}
			]
		},
		{
			id: 's-2',
			title: 'Containers',
			blocks: [
				{ t: 'p', text: 'A container is a steel box that is moved between ships, trains and trucks without unpacking. Sizes are counted in feet.' },
				{
					t: 'table',
					caption: 'Common container types',
					head: ['Type', 'Use'],
					rows: [
						['20 foot', 'Heavy goods such as grain or tiles'],
						['40 foot', 'Light, bulky goods such as furniture or textiles'],
						['40 foot high cube', 'The same as 40 foot with extra height'],
						['Refrigerated', 'Food and medicine that must stay cold']
					]
				},
				{ t: 'call', tone: 'info', title: 'FCL or LCL', text: 'Full container load (FCL) means one buyer fills the container. Less than container load (LCL) means your goods share a container with others. LCL is cheaper for small orders and takes longer.' }
			]
		},
		{
			id: 's-3',
			title: 'The journey in eight steps',
			blocks: [
				{
					t: 'steps',
					steps: [
						{ title: 'Order confirmed', text: 'Buyer and seller agree the goods, price and trade term.' },
						{ title: 'Goods packed and marked', text: 'The seller packs the goods and marks the cartons.' },
						{ title: 'Export clearance', text: 'The exporter clears the goods with customs of the origin country.' },
						{ title: 'Loading at origin', text: 'The goods go into the container and onto the vehicle or ship.' },
						{ title: 'Main transport', text: 'The ship, plane or truck carries the goods across the border.' },
						{ title: 'Import clearance', text: 'Customs of the destination country checks the documents and charges duty and tax.' },
						{ title: 'Unloading and delivery', text: 'The goods are collected from the port and delivered to the buyer.' },
						{ title: 'Goods received', text: 'The buyer checks the goods against the order and confirms.' }
					]
				}
			]
		},
		{
			id: 's-4',
			title: 'Costs you will see',
			blocks: [
				{
					t: 'table',
					caption: 'Costs in an import',
					head: ['Cost', 'What it is', 'Usually paid by'],
					rows: [
						['Goods', 'The price of the products', 'Buyer'],
						['Freight', 'Transport from origin to destination', 'Depends on the trade term'],
						['Insurance', 'Cover for loss or damage on the way', 'Depends on the trade term'],
						['Import duty', 'A tax on goods entering the country, set by the HS code', 'Buyer, unless the term is DDP'],
						['VAT or sales tax', 'A tax on the value of goods once they arrive', 'Buyer, unless the term is DDP'],
						['Local charges', 'Port, handling and agent fees at the destination', 'Buyer']
					]
				},
				{ t: 'p', text: 'Use the landed cost calculator to add these together for your order. It shows an estimate, not a quote.' }
			]
		},
		{
			id: 's-5',
			title: 'How long it takes',
			blocks: [
				{
					t: 'table',
					caption: 'Typical sea transit times',
					head: ['Route', 'Typical time on the water'],
					rows: [
						['South Asia to the Gulf', '5 to 12 days'],
						['China to the Gulf', '18 to 28 days'],
						['South Asia to Europe', '25 to 40 days'],
						['China to the United States west coast', '14 to 25 days']
					]
				},
				{ t: 'call', tone: 'warning', title: 'Times change', text: 'Weather, port queues and holidays change these numbers. Add time for loading, customs and delivery on both ends.' }
			]
		},
		{
			id: 's-6',
			title: 'Customs at the border',
			blocks: [
				{ t: 'p', text: 'Customs checks that the documents match the goods, decides the HS code and collects duty and tax. A wrong code or a missing paper can hold the shipment at the port, and port storage costs money every day.' },
				{ t: 'call', tone: 'info', title: 'Duty versus VAT', text: 'Duty is charged on the value of the goods at the border and depends on the HS code. VAT or sales tax is charged on the goods plus freight plus duty, and many businesses can claim it back. Ask your customs agent how it works in your country.' }
			]
		}
	],
	more: [
		{ href: '/guides/incoterms', title: 'Incoterms guide', text: 'Who pays for what in a deal.' },
		{ href: '/guides/customs-documents', title: 'Customs documents', text: 'The papers a shipment needs.' },
		{ href: '/tools/landed-cost', title: 'Landed cost calculator', text: 'Add up the full cost.' }
	],
	cta: {
		title: 'Know the full cost before you order',
		text: 'Add freight, insurance, duty and tax to the goods price.',
		actions: [{ href: '/tools/landed-cost', label: 'Open the calculator' }, { href: '/tools/hs-code-finder', label: 'Find an HS code', ghost: true }]
	}
};
