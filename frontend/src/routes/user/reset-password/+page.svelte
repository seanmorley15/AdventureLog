<script lang="ts">
	import { page } from '$app/state';
	import { t } from 'svelte-i18n';
	import AuthCard from '#lib/components/auth/AuthCard.svelte';
	import AuthForm from '#lib/components/auth/AuthForm.svelte';
	import { translateCode } from '#lib/translate-code.js';
	import EmailOutline from '~icons/mdi/email-outline';
	import LockReset from '~icons/mdi/lock-reset';

	let { data } = $props();
</script>

<svelte:head>
	<meta name="description" content="Reset your password for AdventureLog." />
</svelte:head>

{#snippet links()}
	<a href="/login" class="link link-primary">{$t('auth.back_to_login')}</a>
{/snippet}

{#if page.form?.success}
	<AuthCard
		title={$t('auth.check_email')}
		text={$t('settings.possible_reset')}
		icon={EmailOutline}
		tone="success"
		scene={data.scene}
		{links}
	/>
{:else}
	<AuthCard
		title={$t('settings.reset_password')}
		text={$t('auth.reset_intro')}
		icon={LockReset}
		scene={data.scene}
		notice={page.form?.message
			? {
					tone: 'error',
					text: translateCode($t, page.form.message, 'settings.generic_error')
				}
			: null}
		{links}
	>
		<AuthForm action="?/forgotPassword" submit={$t('auth.send_reset_link')}>
			<div>
				<label class="field-label" for="email">{$t('auth.email')}</label>
				<input
					name="email"
					type="email"
					id="email"
					class="input w-full"
					autocomplete="email"
					required
				/>
			</div>
		</AuthForm>
	</AuthCard>
{/if}
