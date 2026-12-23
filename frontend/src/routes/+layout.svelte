<script lang="ts">
	import '$lib/styles/tokens.css';
	import '$lib/styles/base.css';
	import '$lib/styles/m6.css';
	import '$lib/styles/design.css';
	import { onMount } from 'svelte';
	import { installNativeEnhancer } from '$lib/ui/native/enhance';
	import '$lib/styles/forms.css';
	import SiteLoader from '$lib/ui/SiteLoader.svelte';
	import StepUpModal from '$lib/ui/security/StepUpModal.svelte';
	let { children } = $props();
	onMount(installNativeEnhancer);
</script>

<SiteLoader />
<a class="skip" href="#main">Skip to content</a>
{@render children()}
<StepUpModal />
