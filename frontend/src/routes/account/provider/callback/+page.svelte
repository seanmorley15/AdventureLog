<script lang="ts">
	import { page } from '$app/state';
	import { t } from 'svelte-i18n';
	import AuthCard from '#lib/components/auth/AuthCard.svelte';
	import AlertCircle from '~icons/mdi/alert-circle-outline';

	let { data } = $props();
</script>

<AuthCard
	title={$t('auth.social_login_error_title')}
	text={$t('auth.social_login_error_desc')}
	icon={AlertCircle}
	tone="warning"
	scene={data.scene}
>
	{#if page.url.searchParams.get('error')}
		<p class="mb-4 text-sm wrap-anywhere text-base-content/70">
			{page.url.searchParams.get('error')}
		</p>
	{/if}
	<a href="/login" class="btn w-full btn-primary">{$t('auth.back_to_login')}</a>
</AuthCard>
