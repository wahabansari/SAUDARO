<script lang="ts">
	import { page } from '$app/state';
	import ChatCircle from 'phosphor-svelte/lib/ChatCircle';
	import Envelope from 'phosphor-svelte/lib/Envelope';
	import Phone from 'phosphor-svelte/lib/Phone';
	import Crumbs from '$lib/ui/m6/Crumbs.svelte';
	import SupportForm from '$lib/ui/m6/SupportForm.svelte';
	import Meta from '$lib/ui/market/Meta.svelte';
	import { contactPrefill, mailLink, phoneLink, whatsappLink } from '$lib/m6/text';

	let { data } = $props();
	const prefill = $derived(contactPrefill(page.url.searchParams));
	const s = $derived(data.site?.support);
	const wa = $derived(whatsappLink(s?.whatsapp));
	const mail = $derived(mailLink(s?.email));
	const tel = $derived(phoneLink(s?.phone));
</script>

<Meta title="Contact support" description="Send a message to Saudaro support about your account, an RFQ, an order, a payment or verification. We reply by email." noindex={page.url.search.length > 0} />
<div class="wrap m6">
	<div class="ph">
	<Crumbs trail={[]} current="Contact support" />
	<h1>Contact support</h1>
	<p class="lead">Tell us what happened. Add your order or RFQ number if you have one.</p>
	</div>
	<div class="m6-contact">
		<SupportForm {prefill} replyText={s?.reply_time_text ?? null} signedIn={data.signedIn} />
		<div style="display:flex;flex-direction:column;gap:12px">
			{#if wa}<div class="card m6-cc"><ChatCircle class="ic" size={26} weight="duotone" aria-hidden="true" /><div><b>WhatsApp</b><p class="muted"><a href={wa} target="_blank" rel="noopener noreferrer">Chat with us</a></p>{#if s?.hours_text}<p class="note">{s.hours_text}</p>{/if}</div></div>{/if}
			{#if mail}<div class="card m6-cc"><Envelope class="ic" size={26} weight="duotone" aria-hidden="true" /><div><b>Email</b><p class="muted"><a href={mail}>{s?.email}</a></p>{#if s?.reply_time_text}<p class="note">{s.reply_time_text}</p>{/if}</div></div>{/if}
			{#if tel}<div class="card m6-cc"><Phone class="ic" size={26} weight="duotone" aria-hidden="true" /><div><b>Phone</b><p class="muted"><a href={tel}>{s?.phone}</a></p>{#if s?.hours_text}<p class="note">{s.hours_text}</p>{/if}</div></div>{/if}
			<div class="card m6-cc"><div><b>Faster answers</b><p class="muted">Many questions are answered in the <a href="/help">help centre</a> and the <a href="/faqs">FAQs</a>.</p></div></div>
		</div>
	</div>
</div>
