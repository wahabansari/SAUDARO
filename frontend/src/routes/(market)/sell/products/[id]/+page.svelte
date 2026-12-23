<script lang="ts">
	import ProductForm from "$lib/sell/ProductForm.svelte";
	let { data } = $props();
</script>

{#key data.product.id}<ProductForm product={data.product} categories={data.categories} role={data.role} />{/key}
