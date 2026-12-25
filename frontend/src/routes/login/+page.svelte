<script lang="ts">
	import { enhance } from '$app/forms';
	import { t } from 'svelte-i18n';
	import { translateCode } from '#lib/translate-code.js';
	import { page } from '$app/state';
	import FileImageBox from '~icons/mdi/file-image-box';
	import GitHub from '~icons/mdi/github';
	import OpenIdConnect from '~icons/mdi/openid';
	import ImageInfoModal from '#lib/components/ImageInfoModal.svelte';
	import type { Background } from '#lib/types.js';

	let isSubmitting = $state(false);

	let { data } = $props();

	let isImageInfoModalOpen = $state(false);

	let socialProviders = $derived(data.props?.socialProviders ?? []);
	let socialOnly: boolean = $derived(data.props?.socialOnly ?? false);

	let quote: { quote: string; author: string } = $derived(
		data.props?.quote ?? { quote: '', author: '' }
	);
	let background: Background = $derived(data.props?.background ?? { url: '' });

	// Which of the two was wrong is not said, so both are marked.
	const loginRefused = $derived(
		['auth.login_error', 'settings.invalid_credentials'].includes(page.form?.message) || undefined
	);

	function handleEnhanceSubmit() {
		isSubmitting = true;
		return async ({
			update,
			result
		}: {
			update: () => Promise<void>;
			result: { type: string };
		}) => {
			if (result.type === 'redirect' || result.type === 'success') {
				await update();
				return;
			}
			isSubmitting = false;
			await update();
		};
	}
</script>

{#if isImageInfoModalOpen}
	<ImageInfoModal {background} on:close={() => (isImageInfoModalOpen = false)} />
{/if}

<div class="min-h-[calc(100dvh-var(--navbar-height))] bg-base-200">
	<!-- Background image if provided -->
	{#if background.url}
		<div
			class="fixed inset-0 bg-cover bg-center bg-no-repeat"
			style="background-image: url('{background.url}')"
		></div>
	{/if}

	<div
		class="main-container relative z-10 min-h-[calc(100dvh-var(--navbar-height))] flex items-center justify-center p-4"
	>
		<div class="w-full max-w-5xl">
			<div class="card bg-base-100 shadow-2xl">
				<div class="card-body p-0">
					<div class="grid lg:grid-cols-2 min-h-[600px]">
						<!-- Login Section -->
						<div class="p-8 lg:p-12 flex flex-col justify-center">
							<!-- Header -->
							<div class="text-center mb-8">
								<div class="mb-4">
									<h1 class="text-3xl font-bold text-primary mb-1">AdventureLog</h1>
									<div class="w-12 h-1 bg-primary mx-auto rounded-sm"></div>
								</div>
								<h2 class="text-4xl font-bold text-base-content mb-2">{$t('auth.login')}</h2>
							</div>

							<!-- Form / Social Only -->
							<div class="max-w-sm mx-auto w-full">
								{#if socialOnly}
									{#if socialProviders.length > 0}
										<div class="space-y-2">
											<div class="divider text-sm">{$t('auth.or_3rd_party')}</div>
											{#each socialProviders as provider}
												<a
													href={provider.url}
													class="btn btn-outline w-full flex items-center gap-2"
												>
													{#if provider.provider === 'github'}
														<GitHub class="w-4 h-4" />
													{:else if provider.provider === 'openid_connect'}
														<OpenIdConnect class="w-4 h-4" />
													{/if}
													Continue with {provider.name}
												</a>
											{/each}
										</div>
									{/if}

									<div class="flex justify-between text-sm mt-6 pt-4 border-t border-base-300">
										<a href="/signup" class="link link-primary">{$t('auth.signup')}</a>
										<a href="/user/reset-password" class="link link-primary"
											>{$t('auth.forgot_password')}</a
										>
									</div>
								{:else}
									<form method="post" use:enhance={handleEnhanceSubmit} class="space-y-4">
										<!-- Username or email -->
										<div class="flex flex-col">
											<label class="field-label" for="username"
												>{$t('auth.username_or_email')}</label
											>
											<input
												name="username"
												id="username"
												type="text"
												class="input w-full focus:input-primary"
												placeholder={$t('auth.enter_username_or_email')}
												autocomplete="username"
												aria-invalid={loginRefused}
											/>
										</div>

										<!-- Password -->
										<div class="flex flex-col">
											<label class="field-label" for="password">{$t('auth.password')}</label>
											<input
												type="password"
												name="password"
												id="password"
												class="input w-full focus:input-primary"
												placeholder={$t('auth.enter_password')}
												autocomplete="current-password"
												aria-invalid={loginRefused}
											/>
										</div>

										<!-- TOTP / recovery code -->
										{#if page.form?.mfa_required}
											<div class="flex flex-col">
												<label class="field-label" for="totp">{$t('auth.totp')}</label>
												<input
													type="text"
													name="totp"
													id="totp"
													autocomplete="one-time-code"
													class="input w-full focus:input-primary"
													placeholder={$t('auth.totp_placeholder')}
												/>
												<label class="field-hint" for="totp">{$t('auth.totp_hint')}</label>
											</div>
										{/if}

										<!-- Submit Button -->
										<div class="flex flex-col mt-6">
											<button type="submit" class="btn btn-primary w-full" disabled={isSubmitting}>
												{#if isSubmitting}
													<span class="loading loading-spinner"></span>
													<span class="ml-2">{$t('auth.logging_in')}...</span>
												{:else}
													{$t('auth.login')}
												{/if}
											</button>
										</div>

										<!-- Status / Error Message -->

										{#if page.form?.email_verification_required}
											<div class="alert alert-warning mt-4">
												<span>{$t('auth.user_email_verification_required')}</span>
											</div>
										{:else if (page.form?.message && page.form?.message.length > 1) || page.form?.type === 'error'}
											<div class="alert alert-error mt-4" role="alert">
												<span>{translateCode($t, page.form.message, 'auth.login_error')}</span>
											</div>
										{/if}

										<!-- Social Login -->
										{#if socialProviders.length > 0}
											<div class="divider text-sm">{$t('auth.or_3rd_party')}</div>

											<div class="space-y-2">
												{#each socialProviders as provider}
													<a
														href={provider.url}
														class="btn btn-outline w-full flex items-center gap-2"
													>
														{#if provider.provider === 'github'}
															<GitHub class="w-4 h-4" />
														{:else if provider.provider === 'openid_connect'}
															<OpenIdConnect class="w-4 h-4" />
														{/if}
														Continue with {provider.name}
													</a>
												{/each}
											</div>
										{/if}

										<!-- Footer Links -->
										<div class="flex justify-between text-sm mt-6 pt-4 border-t border-base-300">
											<a href="/signup" class="link link-primary">{$t('auth.signup')}</a>
											<a href="/user/reset-password" class="link link-primary"
												>{$t('auth.forgot_password')}</a
											>
										</div>
									</form>
								{/if}
							</div>
						</div>

						<!-- Quote/Info Section -->
						<div
							class="bg-primary/5 p-8 lg:p-12 flex items-center justify-center border-l border-base-300"
						>
							<div class="text-center max-w-md">
								{#if quote && quote.quote}
									<div class="space-y-4">
										<div class="text-6xl text-primary/30 mb-2">"</div>
										<blockquote class="text-lg font-medium text-base-content leading-relaxed">
											{quote.quote}
										</blockquote>
										<footer class="text-base-content/70 font-medium">
											— {quote.author}
										</footer>
									</div>
								{/if}
							</div>
						</div>
					</div>
				</div>
			</div>
		</div>
	</div>

	<!-- Image Info Button -->
	{#if background.url}
		<button
			class="btn btn-circle btn-sm fixed bottom-4 right-4 bg-base-100/80 border-base-300 z-20"
			onclick={() => (isImageInfoModalOpen = true)}><FileImageBox class="w-4 h-4" /></button
		>
	{/if}
</div>

<svelte:head>
	<title>{$t('auth.login')} · AdventureLog</title>
	<meta
		name="description"
		content="Login to your AdventureLog account to start logging your adventures!"
	/>
</svelte:head>

<style>
	.input:focus {
		outline: 2px solid var(--color-primary);
		outline-offset: 2px;
	}
</style>
