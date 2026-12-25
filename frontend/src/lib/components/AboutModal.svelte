<script lang="ts">
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import { createEventDispatcher } from 'svelte';
	import { onMount } from 'svelte';
	import { t } from 'svelte-i18n';
	import { copyrightYear, versionChangelog, appVersion } from '#lib/config.js';
	import { copyToClipboard } from '#lib/index.js';
	import { addToast } from '#lib/toasts.js';
	import AppVersionDisplay from '#lib/components/shared/AppVersionDisplay.svelte';

	import AccountIcon from '~icons/mdi/account-circle';
	import MapSearch from '~icons/mdi/map-search-outline';
	import ScaleBalance from '~icons/mdi/scale-balance';
	import InformationIcon from '~icons/mdi/information-outline';
	import GitHubIcon from '~icons/mdi/github';
	import HeartIcon from '~icons/mdi/heart';
	import BookOpenIcon from '~icons/mdi/book-open-page-variant';
	import DiscordIcon from '~icons/mdi/discord';
	import OpenInNewIcon from '~icons/mdi/open-in-new';
	import ContentCopyIcon from '~icons/mdi/content-copy';
	import CheckIcon from '~icons/mdi/check';

	const dispatch = createEventDispatcher();

	let integrations: Record<string, boolean> | null = $state(null);
	let versionCopied = $state(false);
	let copyResetTimeout: ReturnType<typeof setTimeout> | undefined;

	onMount(() => {
		void (async () => {
			const response = await fetch('/api/integrations');
			if (response.ok) {
				integrations = await response.json();
			} else {
				integrations = null;
			}
		})();

		return () => {
			if (copyResetTimeout) clearTimeout(copyResetTimeout);
		};
	});

	async function copyVersion() {
		try {
			await copyToClipboard(appVersion);
			versionCopied = true;
			addToast('success', $t('adventures.copied_to_clipboard'));
			if (copyResetTimeout) clearTimeout(copyResetTimeout);
			copyResetTimeout = setTimeout(() => {
				versionCopied = false;
			}, 2000);
		} catch {
			addToast('error', $t('adventures.copy_failed'));
		}
	}
</script>

<AppDialog
	icon={InformationIcon}
	title={$t('navbar.about')}
	subtitle={$t('about.thank_you')}
	onClose={() => dispatch('close')}
>
	<div class="space-y-4">
		<div
			class="flex items-center gap-4 rounded-box bg-gradient-to-r from-primary to-secondary p-4 text-primary-content sm:p-5"
		>
			<div class="shrink-0 rounded-2xl bg-base-100/20 p-2.5">
				<img src="/favicon.png" alt="" class="h-11 w-11" />
			</div>
			<div class="min-w-0 flex-1">
				<AppVersionDisplay variant="inverse" />
				<a
					href={versionChangelog}
					target="_blank"
					rel="noopener noreferrer"
					class="mt-1 inline-flex items-center gap-1 text-sm link"
				>
					{$t('about.view_changelog')}
					<OpenInNewIcon class="h-3.5 w-3.5" />
				</a>
			</div>
			<button
				type="button"
				class="btn btn-square btn-ghost btn-sm text-primary-content hover:bg-base-100/20"
				aria-label={$t('about.copy_version')}
				title={$t('about.copy_version')}
				onclick={copyVersion}
			>
				{#if versionCopied}
					<CheckIcon class="w-4 h-4" />
				{:else}
					<ContentCopyIcon class="w-4 h-4" />
				{/if}
			</button>
		</div>

		<section class="flex items-center gap-3 rounded-box border border-base-300 p-4">
			<div class="rounded-xl bg-primary/10 p-2"><AccountIcon class="h-6 w-6 text-primary" /></div>
			<div class="min-w-0">
				<a
					href="https://seanmorley.com"
					target="_blank"
					rel="noopener noreferrer"
					class="font-semibold link link-primary">Sean Morley</a
				>
				<p class="text-sm text-base-content/70">{$t('about.developer')}</p>
			</div>
			<p class="ml-auto text-right text-sm text-base-content/70">{$t('about.message')}</p>
		</section>

		<div class="grid gap-4 sm:grid-cols-2">
			<section class="rounded-box border border-base-300 p-4">
				<h3 class="mb-2 flex items-center gap-2 font-semibold">
					<MapSearch class="h-5 w-5 text-primary" />
					{$t('about.attributions')}
				</h3>
				<div class="space-y-1 text-sm text-base-content/70">
					{#if integrations?.google_maps}
						<p class="m-0">
							{$t('about.nominatim_1')}
							<a
								href="https://developers.google.com/maps/terms"
								target="_blank"
								rel="noopener noreferrer"
								class="link link-primary font-medium"
							>
								Google Maps Platform
							</a>
						</p>
					{:else if integrations && !integrations.google_maps}
						<p class="m-0">
							{$t('about.nominatim_1')}
							<a
								href="https://operations.osmfoundation.org/policies/nominatim/"
								target="_blank"
								rel="noopener noreferrer"
								class="link link-primary font-medium"
							>
								OpenStreetMap Nominatim
							</a>
						</p>
					{:else}
						<p class="m-0">{$t('about.generic_attributions')}</p>
					{/if}
					<p class="m-0 text-xs text-base-content/70">{$t('about.other_attributions')}</p>
				</div>
			</section>
			<section class="rounded-box border border-base-300 p-4">
				<h3 class="mb-2 flex items-center gap-2 font-semibold">
					<ScaleBalance class="h-5 w-5 text-primary" />
					{$t('about.license_info')}
				</h3>
				<div class="space-y-1 text-sm text-base-content/70">
					<p class="m-0">
						© {copyrightYear}
						<a
							href="https://seanmorley.com"
							target="_blank"
							rel="noopener noreferrer"
							class="link link-primary"
						>
							Sean Morley
						</a>
					</p>
					<p class="m-0">{$t('about.license')}</p>
					<a
						href="https://github.com/seanmorley15/AdventureLog/blob/main/LICENSE"
						target="_blank"
						rel="noopener noreferrer"
						class="inline-flex items-center gap-1 link link-primary text-sm font-medium"
					>
						{$t('about.view_license')}
						<OpenInNewIcon class="w-3.5 h-3.5" />
					</a>
				</div>
			</section>
		</div>

		<div class="grid grid-cols-2 sm:grid-cols-4 gap-2">
			<a
				href="https://github.com/seanmorley15/AdventureLog"
				target="_blank"
				rel="noopener noreferrer"
				class="group flex flex-col items-center gap-2 rounded-xl border border-base-300/70 p-3 text-center transition-colors hover:bg-base-200 hover:border-primary/30"
			>
				<GitHubIcon class="w-5 h-5 text-primary" />
				<span class="text-xs font-medium">GitHub</span>
			</a>
			<a
				href="https://seanmorley.com/sponsor"
				target="_blank"
				rel="noopener noreferrer"
				class="group flex flex-col items-center gap-2 rounded-xl border border-base-300/70 p-3 text-center transition-colors hover:bg-base-200 hover:border-primary/30"
			>
				<HeartIcon class="w-5 h-5 text-primary" />
				<span class="text-xs font-medium">{$t('about.sponsor')}</span>
			</a>
			<a
				href="https://adventurelog.app"
				target="_blank"
				rel="noopener noreferrer"
				class="group flex flex-col items-center gap-2 rounded-xl border border-base-300/70 p-3 text-center transition-colors hover:bg-base-200 hover:border-primary/30"
			>
				<BookOpenIcon class="w-5 h-5 text-primary" />
				<span class="text-xs font-medium">{$t('navbar.documentation')}</span>
			</a>
			<a
				href="https://discord.gg/wRbQ9Egr8C"
				target="_blank"
				rel="noopener noreferrer"
				class="group flex flex-col items-center gap-2 rounded-xl border border-base-300/70 p-3 text-center transition-colors hover:bg-base-200 hover:border-primary/30"
			>
				<DiscordIcon class="w-5 h-5 text-primary" />
				<span class="text-xs font-medium">Discord</span>
			</a>
		</div>
	</div>
</AppDialog>
