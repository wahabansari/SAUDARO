<script lang="ts" generics="T">
	import type { Component, Snippet } from 'svelte';
	import { invalidateAll } from '$app/navigation';
	import CloudSlash from 'phosphor-svelte/lib/CloudSlash';
	import ArrowClockwise from 'phosphor-svelte/lib/ArrowClockwise';
	import Pending from './Pending.svelte';
	import StateMessage from './StateMessage.svelte';

	type Icon = Component<{ size?: number; weight?: 'duotone' }>;
	// One place for "data from the API": a skeleton while it loads, a centred message if it is empty or failed, the content otherwise.
	let {
		promise,
		kind = 'cards',
		count = 4,
		what,
		emptyIcon,
		emptyTitle,
		emptyText,
		isEmpty = (v: T) => Array.isArray(v) && v.length === 0,
		children
	}: {
		promise: Promise<T | null>;
		kind?: 'cards' | 'tiles' | 'rows' | 'stores';
		count?: number;
		what: string;
		emptyIcon: Icon;
		emptyTitle: string;
		emptyText: string;
		isEmpty?: (v: T) => boolean;
		children: Snippet<[T]>;
	} = $props();
	let retrying = $state(false);
	async function retry() {
		retrying = true;
		await invalidateAll();
		retrying = false;
	}
</script>

{#await promise}
	<Pending {kind} {count} {what} />
{:then value}
	{#if value === null || value === undefined}
		<StateMessage icon={CloudSlash} tone="warn" title="We could not load {what}" text="The connection dropped before the data arrived. Your information is safe. Please try again.">
			<button class="btn btn-o" type="button" onclick={retry} disabled={retrying}><ArrowClockwise size={16} weight="duotone" aria-hidden="true" />{retrying ? 'Trying…' : 'Try again'}</button>
		</StateMessage>
	{:else if isEmpty(value)}
		<StateMessage icon={emptyIcon} title={emptyTitle} text={emptyText} />
	{:else}
		{@render children(value)}
	{/if}
{:catch}
	<StateMessage icon={CloudSlash} tone="warn" title="We could not load {what}" text="Something went wrong on our side. Please try again in a moment.">
		<button class="btn btn-o" type="button" onclick={retry}><ArrowClockwise size={16} weight="duotone" aria-hidden="true" />Try again</button>
	</StateMessage>
{/await}
