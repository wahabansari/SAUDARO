<script lang="ts">
	// Presentation only.
</script>

<a class="logo" href="/" aria-label="Saudaro home">
	<svg viewBox="0 0 58 58" width="30" height="30" aria-hidden="true">
		<mask id="logo-mask" maskUnits="userSpaceOnUse" x="0" y="0" width="58" height="58">
			<rect width="58" height="58" fill="#fff" />
			<g transform="translate(-3 -3)" fill="#000" stroke="#000" stroke-width="1.6" stroke-linejoin="round">
				<path d="M0 17.5H36V13L51.5 21L36 29V24.5H0Z" />
				<path d="M64 39.5H28V35L12.5 43L28 51V46.5H64Z" />
			</g>
		</mask>
		<rect width="58" height="58" rx="15" fill="var(--brand)" mask="url(#logo-mask)" />
	</svg>
	<span>Saudaro</span>
</a>

<style>
	.logo {
		display: inline-flex;
		align-items: center;
		gap: 10px;
		color: var(--ink);
		font-size: 20px;
		font-weight: 600;
		letter-spacing: -0.015em;
	}
	.logo:hover {
		text-decoration: none;
	}
</style>
