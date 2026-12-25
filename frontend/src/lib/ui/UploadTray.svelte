<script lang="ts">
	import { uploads } from '$lib/rfq/uploads.svelte';
	import UploadSimple from 'phosphor-svelte/lib/UploadSimple';
</script>

{#if uploads.list.length}
	<div class="up-tray" role="status" aria-live="polite">
		{#each uploads.list as u (u.id)}
			<div class="up-item">
				<div class="up-row"><UploadSimple size={16} weight="duotone" aria-hidden="true" /><span class="up-name">{u.name}</span><b>{u.phase === 'processing' ? 'Processing…' : `${u.percent}%`}</b></div>
				<div class="up-track"><i class:ind={u.phase === 'processing'} style="width:{u.phase === 'processing' ? 100 : u.percent}%"></i></div>
			</div>
		{/each}
	</div>
{/if}

<style>
	.up-tray { position: fixed; right: 16px; bottom: 16px; z-index: 90; display: flex; flex-direction: column; gap: 8px; width: min(320px, calc(100vw - 32px)); }
	.up-item { background: #fff; border: 1px solid var(--line2); border-radius: 10px; padding: 10px 12px; box-shadow: 0 6px 20px rgba(16, 24, 40, 0.14); }
	.up-row { display: flex; align-items: center; gap: 8px; font-size: 13px; color: var(--ink2); }
	.up-name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
	.up-track { height: 6px; border-radius: 99px; background: var(--s2); margin-top: 8px; overflow: hidden; }
	.up-track i { display: block; height: 100%; background: var(--brand); border-radius: inherit; transition: width 0.15s ease; }
	.up-track i.ind { animation: up-pulse 1.1s ease-in-out infinite; }
	@keyframes up-pulse { 50% { opacity: 0.45; } }
</style>
