<script lang="ts">
	import { navigating } from '$app/state';
	import { t } from 'svelte-i18n';
</script>

{#if navigating.to}
	<div
		class="progress-line fixed inset-x-0 top-0 z-60 h-1 origin-left bg-primary"
		role="progressbar"
		aria-label={$t('navbar.loading')}
	></div>
{/if}

<style>
	/* A page that opens at once shows nothing; after 150 ms the bar appears and creeps on. */
	.progress-line {
		transform: scaleX(0);
		animation: creep 8s cubic-bezier(0.1, 0.7, 0.2, 1) 150ms forwards;
	}
	@keyframes creep {
		from {
			transform: scaleX(0.1);
		}
		to {
			transform: scaleX(0.9);
		}
	}
</style>
