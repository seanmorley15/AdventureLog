<script lang="ts">
	import { page } from '$app/state';
	import { t } from 'svelte-i18n';
	import AuthCard from '#lib/components/auth/AuthCard.svelte';
	import AuthForm from '#lib/components/auth/AuthForm.svelte';
	import PasswordRequirements from '#lib/components/auth/PasswordRequirements.svelte';
	import { translateCode } from '#lib/translate-code.js';
	import AlertCircle from '~icons/mdi/alert-circle-outline';
	import LockReset from '~icons/mdi/lock-reset';

	let { data } = $props();

	let password = $state('');
</script>

<svelte:head>
	<meta
		name="description"
		content="Confirm your password reset and create a new password for AdventureLog."
	/>
</svelte:head>

{#snippet links()}
	<a href="/login" class="link link-primary">{$t('auth.back_to_login')}</a>
{/snippet}

{#if !data.keyWorks}
	<AuthCard
		title={$t('auth.link_expired')}
		text={$t('auth.reset_link_expired')}
		icon={AlertCircle}
		tone="warning"
		scene={data.scene}
		{links}
	>
		<a href="/user/reset-password" class="btn w-full btn-primary">{$t('auth.new_link')}</a>
	</AuthCard>
{:else}
	<AuthCard
		title={$t('auth.choose_password')}
		icon={LockReset}
		scene={data.scene}
		notice={page.form?.message
			? {
					tone: 'error',
					text: translateCode($t, page.form.message, 'settings.generic_error', page.form.values)
				}
			: null}
		{links}
	>
		<AuthForm submit={$t('auth.save_password')}>
			<div>
				<label class="field-label" for="password">{$t('auth.password')}</label>
				<input
					type="password"
					id="password"
					name="password"
					autocomplete="new-password"
					minlength={data.passwordPolicy.min_length}
					bind:value={password}
					required
					class="input w-full"
				/>
			</div>
			<PasswordRequirements policy={data.passwordPolicy} {password} />
			<div>
				<label class="field-label" for="confirm_password">{$t('auth.confirm_password')}</label>
				<input
					type="password"
					id="confirm_password"
					name="confirm_password"
					autocomplete="new-password"
					required
					class="input w-full"
				/>
			</div>
		</AuthForm>
	</AuthCard>
{/if}
