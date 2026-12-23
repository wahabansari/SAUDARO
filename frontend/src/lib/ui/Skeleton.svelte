<script lang="ts">
	// Loading placeholders that match the shape of what is coming. `kind` picks the layout.
	let { kind = 'cards', count = 4 }: { kind?: 'cards' | 'tiles' | 'rows' | 'stores'; count?: number } = $props();
</script>

<div class="sk sk-{kind}" role="status" aria-label="Loading">
	{#each Array.from({ length: count }, (_, i) => i) as i (i)}
		{#if kind === 'cards'}
			<div class="card skc"><i class="shim" style="aspect-ratio:4/3;border-radius:8px"></i><i class="shim" style="height:10px;width:40%"></i><i class="shim" style="height:16px;width:90%"></i><i class="shim" style="height:12px;width:60%"></i><i class="shim" style="height:34px"></i></div>
		{:else if kind === 'tiles'}
			<div class="card skt"><i class="shim" style="width:52px;height:52px;border-radius:14px"></i><span class="col g8" style="flex:1"><i class="shim" style="height:14px;width:70%"></i><i class="shim" style="height:11px;width:40%"></i></span></div>
		{:else if kind === 'stores'}
			<div class="card skc"><i class="shim" style="height:70px;border-radius:8px"></i><i class="shim" style="width:48px;height:48px;border-radius:12px"></i><i class="shim" style="height:16px;width:70%"></i><i class="shim" style="height:12px;width:50%"></i><i class="shim" style="height:34px"></i></div>
		{:else}
			<div class="card skr"><i class="shim" style="height:16px;width:60%"></i><i class="shim" style="height:12px;width:35%"></i><i class="shim" style="height:12px;width:50%"></i></div>
		{/if}
	{/each}
</div>

<style>
	.sk {
		display: grid;
		gap: 16px;
	}
	.sk-cards,
	.sk-stores {
		grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
	}
	.sk-tiles {
		grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
	}
	.skc,
	.skr {
		padding: 14px;
		display: flex;
		flex-direction: column;
		gap: 12px;
	}
	.skt {
		padding: 18px;
		display: flex;
		gap: 16px;
		align-items: center;
	}
	.shim {
		display: block;
		border-radius: 6px;
		background: linear-gradient(100deg, #eef3fb 30%, #f9fbff 50%, #eef3fb 70%) 0 0 / 220% 100%;
		animation: shimmer 1.3s ease-in-out infinite;
	}
	@keyframes shimmer {
		from {
			background-position: 120% 0;
		}
		to {
			background-position: -100% 0;
		}
	}
</style>
