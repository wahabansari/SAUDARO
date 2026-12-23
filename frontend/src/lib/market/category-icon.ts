import type { Component } from 'svelte';
import Grains from 'phosphor-svelte/lib/Grains';
import TShirt from 'phosphor-svelte/lib/TShirt';
import Handbag from 'phosphor-svelte/lib/Handbag';
import Stethoscope from 'phosphor-svelte/lib/Stethoscope';
import Pepper from 'phosphor-svelte/lib/Pepper';
import Orange from 'phosphor-svelte/lib/Orange';
import SoccerBall from 'phosphor-svelte/lib/SoccerBall';
import Mountains from 'phosphor-svelte/lib/Mountains';
import Fish from 'phosphor-svelte/lib/Fish';
import Package from 'phosphor-svelte/lib/Package';

type Icon = Component<{ size?: number; weight?: 'duotone'; 'aria-hidden'?: 'true' }>;
const RULES: Array<[RegExp, Icon]> = [
	[/rice|grain|wheat|flour/i, Grains as Icon],
	[/textile|apparel|cotton|fabric|knit|denim|cloth/i, TShirt as Icon],
	[/leather|glove|footwear|bag/i, Handbag as Icon],
	[/surgical|medical|dental|health/i, Stethoscope as Icon],
	[/spice|salt|chilli|pepper/i, Pepper as Icon],
	[/fruit|vegetable|citrus|fresh/i, Orange as Icon],
	[/sport|football|ball/i, SoccerBall as Icon],
	[/stone|mineral|marble|granite|onyx/i, Mountains as Icon],
	[/fish|seafood|shrimp/i, Fish as Icon]
];

/** The icon that best matches a category name, so a tile looks like what it holds. */
export function categoryIcon(name: string): Icon {
	return RULES.find(([re]) => re.test(name))?.[1] ?? (Package as Icon);
}
