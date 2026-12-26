<script lang="ts">
	import { t } from 'svelte-i18n';
	import AuthCard from '#lib/components/auth/AuthCard.svelte';
	import AlertCircle from '~icons/mdi/alert-circle-outline';
	import EmailCheck from '~icons/mdi/email-check-outline';

	let { data } = $props();
</script>

<svelte:head>
	<meta name="description" content="View your email verification status for AdventureLog." />
</svelte:head>

{#if data.verified}
	<AuthCard
		title={$t('settings.email_verified')}
		text={$t('settings.email_verified_success')}
		icon={EmailCheck}
		tone="success"
		scene={data.scene}
	>
		<a href="/login" class="btn w-full btn-primary">{$t('auth.login')}</a>
	</AuthCard>
{:else}
	<AuthCard
		title={$t('auth.link_expired')}
		text={$t(data.user ? 'auth.verify_link_expired_settings' : 'auth.verify_link_expired')}
		icon={AlertCircle}
		tone="warning"
		scene={data.scene}
	>
		<a href={data.user ? '/settings?tab=emails' : '/login'} class="btn w-full btn-primary">
			{$t(data.user ? 'navbar.settings' : 'auth.login')}
		</a>
	</AuthCard>
{/if}
