<script lang="ts">
	import ProductForm from "$lib/sell/ProductForm.svelte";
	let { data } = $props();
</script>

<ProductForm product={null} categories={data.categories} role={data.role} />
