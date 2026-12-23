<script lang="ts">
	// Stripe-style arrow: a chevron at rest. On hover of the link or button around it, the shaft draws in and the head nudges right.
	let { size = 12 }: { size?: number } = $props();
</script>

<svg class="sar" width={size} height={size} viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path class="ln" d="M1 6h10" /><path class="hd" d="M6.5 2.5L10 6l-3.5 3.5" /></svg>
