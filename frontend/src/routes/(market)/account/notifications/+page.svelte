<script lang="ts">
	import { call, describe } from '$lib/rfq/client';
	import { PREF_LABELS } from '$lib/account/types';
	import { toasts } from '$lib/market/state.svelte';
	import Alert from '$lib/ui/Alert.svelte';

	let { data } = $props();
	let state = $state<Record<string, boolean>>({});
	$effect(() => {
		state = Object.fromEntries(data.prefs.map((p) => [p.event_key, p.email_enabled]));
	});
	let timer: ReturnType<typeof setTimeout> | undefined;
	// Switching is instant. The list is saved together a moment later, and rolled back if it fails.
	function flip(key: string) {
		const before = { ...state };
		state[key] = !state[key];
		clearTimeout(timer);
		timer = setTimeout(async () => {
			try {
				await call('PUT', 'me/notification-preferences', { preferences: Object.entries(state).map(([event_key, email_enabled]) => ({ event_key, email_enabled })) });
			} catch (e) {
				state = before;
				toasts.push(describe(e));
			}
		}, 400);
	}
</script>

<section class="card ac-card">
	<h2>Email notifications</h2>
	<p class="muted sm">In-app notifications always show in the bell. These switches control which ones also reach your email.</p>
	<div>
		{#each Object.entries(state) as [key, on] (key)}
			<div class="ac-sw">
				<div class="grow"><b>{PREF_LABELS[key]?.[0] ?? key}</b><small>{PREF_LABELS[key]?.[1] ?? ''}</small></div>
				<button type="button" role="switch" aria-checked={on} aria-label={PREF_LABELS[key]?.[0] ?? key} class="btn sm {on ? 'btn-p' : 'btn-o'}" onclick={() => flip(key)}>{on ? 'On' : 'Off'}</button>
			</div>
		{/each}
	</div>
	<Alert variant="info">Security emails, such as a password change or a new sign-in, are always sent.</Alert>
</section>
