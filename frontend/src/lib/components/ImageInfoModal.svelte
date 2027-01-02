<script lang="ts">
	import ImageIcon from '~icons/mdi/image-outline';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import type { Background } from '#lib/types.js';
	import { createEventDispatcher } from 'svelte';
	const dispatch = createEventDispatcher();
	import { t } from 'svelte-i18n';

	import AccountIcon from '~icons/mdi/account';
	import LocationIcon from '~icons/mdi/map-marker';
	import DiscordIcon from '~icons/mdi/discord';
	interface Props {
		background: Background;
	}

	let { background }: Props = $props();
</script>

<AppDialog
	size="sm"
	icon={ImageIcon}
	title={$t('settings.about_this_background')}
	onClose={() => dispatch('close')}
>
	<div class="space-y-4">
		<!-- Image Preview -->
		{#if background.url}
			<div class="w-full h-32 bg-base-200 rounded-lg overflow-hidden">
				<img
					src={background.url}
					alt={$t('settings.background_preview')}
					class="w-full h-full object-cover"
				/>
			</div>
		{/if}

		<!-- Author Info -->
		{#if background.author && background.author.trim() !== ''}
			<div class="flex items-center gap-3">
				<div class="w-8 h-8 bg-primary/10 rounded-full flex items-center justify-center shrink-0">
					<AccountIcon class="w-4 h-4 text-primary" />
				</div>
				<div>
					<p class="text-sm font-medium text-base-content/70">{$t('settings.photo_by')}</p>
					<p class="font-medium text-base-content">{background.author}</p>
				</div>
			</div>
		{/if}

		<!-- Location Info -->
		{#if background.location && background.location.trim() !== ''}
			<div class="flex items-center gap-3">
				<div class="w-8 h-8 bg-primary/10 rounded-full flex items-center justify-center shrink-0">
					<LocationIcon class="w-4 h-4 text-primary" />
				</div>
				<div>
					<p class="text-sm font-medium text-base-content/70">{$t('adventures.location')}</p>
					<p class="font-medium text-base-content">{background.location}</p>
				</div>
			</div>
		{/if}

		<!-- Community Info -->
		<div class="border-t border-base-300 pt-4">
			<div class="flex items-start gap-3">
				<div
					class="w-8 h-8 bg-primary/10 rounded-full flex items-center justify-center shrink-0 mt-0.5"
				>
					<DiscordIcon class="w-4 h-4 text-primary" />
				</div>
				<div>
					<p class="font-medium text-base-content mb-1">{$t('settings.join_discord')}</p>
					<p class="text-sm text-base-content/70 mb-3">
						{$t('settings.join_discord_desc')}
					</p>
					<a
						href="https://discord.gg/wRbQ9Egr8C"
						target="_blank"
						rel="noopener noreferrer"
						class="btn btn-primary btn-sm"
					>
						<DiscordIcon class="w-4 h-4" />
						{$t('settings.join_discord')}
					</a>
				</div>
			</div>
		</div>
	</div>
</AppDialog>
