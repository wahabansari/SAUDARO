<script lang="ts">
	import Button from '$lib/ui/Button.svelte';

	let { pageKey }: { pageKey: string } = $props();
	let phase = $state<'ask' | 'comment' | 'thanks'>('ask');
	let comment = $state('');
	let busy = $state(false);
	let failed = $state(false);

	async function send(vote: 'yes' | 'no', text?: string): Promise<boolean> {
		busy = true;
		failed = false;
		try {
			const res = await fetch('/api/v1/public/feedback', {
				method: 'POST',
				headers: { origin: location.origin, 'content-type': 'application/json' },
				body: JSON.stringify({ page_key: pageKey, vote, ...(text ? { comment: text } : {}) })
			});
			if (!res.ok) throw new Error(String(res.status));
			return true;
		} catch {
			failed = true;
			return false;
		} finally {
			busy = false;
		}
	}
	async function yes() {
		if (await send('yes')) phase = 'thanks';
	}
	async function no() {
		if (await send('no')) phase = 'comment';
	}
	async function sendComment() {
		const t = comment.trim();
		if (!t) return;
		if (await send('no', t.slice(0, 500))) phase = 'thanks';
	}
</script>

<div class="m6-fb" role="group" aria-label="Was this page helpful?">
	{#if phase === 'ask'}
		<div class="row">
			<b>Was this page helpful?</b>
			<Button variant="outline" size="sm" disabled={busy} onclick={yes}>Yes</Button>
			<Button variant="outline" size="sm" disabled={busy} onclick={no}>No</Button>
		</div>
	{:else if phase === 'comment'}
		<label for="fb-c"><b>What was missing?</b> <span class="cnt">(optional, up to 500 characters)</span></label>
		<textarea id="fb-c" bind:value={comment} maxlength="500" dir="auto"></textarea>
		<div class="row" style="margin-top:8px">
			<Button size="sm" loading={busy} disabled={!comment.trim()} onclick={sendComment}>Send</Button>
			<Button variant="text" size="sm" onclick={() => (phase = 'thanks')}>Skip</Button>
			<span class="cnt">{comment.length}/500</span>
		</div>
	{/if}
	<p aria-live="polite" class="bar-in" style="margin:0">{#if phase === 'thanks'}Thank you for telling us.{/if}</p>
	{#if failed}<p role="alert" class="err" style="color:var(--bad);margin-top:6px">We could not send that. Please try again.</p>{/if}
</div>
