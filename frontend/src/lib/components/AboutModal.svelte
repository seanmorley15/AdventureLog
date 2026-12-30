<script lang="ts">
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import { createEventDispatcher } from 'svelte';
	import { onMount, type Snippet } from 'svelte';
	import { t } from 'svelte-i18n';
	import {
		appCodename,
		appTitle,
		appVersion,
		copyrightYear,
		versionChangelog
	} from '#lib/config.js';
	import { copyToClipboard } from '#lib/index.js';
	import { addToast } from '#lib/toasts.js';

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

	const links = [
		{ href: 'https://adventurelog.app', icon: BookOpenIcon, label: 'navbar.documentation' },
		{ href: 'https://discord.gg/wRbQ9Egr8C', icon: DiscordIcon, label: 'navbar.discord' },
		{
			href: 'https://github.com/seanmorley15/AdventureLog',
			icon: GitHubIcon,
			label: 'about.source_code'
		},
		{ href: 'https://seanmorley.com/sponsor', icon: HeartIcon, label: 'about.sponsor' }
	];
	const mapCredits = [
		{ href: 'https://www.openstreetmap.org/copyright', name: '© OpenStreetMap' },
		{ href: 'https://openmaptiles.org', name: '© OpenMapTiles' },
		// Lists the agencies behind the elevation data, who ask to be named.
		{
			href: 'https://github.com/tilezen/joerd/blob/master/docs/attribution.md',
			name: 'Mapzen Terrain Tiles'
		}
	];
	// The heart in the sentence is drawn as an icon.
	const madeWith = $derived($t('about.message').split(/❤\uFE0F?/u));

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

{#snippet row(Icon: typeof AccountIcon, title: string, body: Snippet)}
	<div class="flex gap-3 py-3 first:pt-0 last:pb-0">
		<Icon class="mt-0.5 h-5 w-5 shrink-0 text-primary" />
		<div class="min-w-0 text-sm">
			<h3 class="font-semibold">{title}</h3>
			<div class="text-base-content/70">{@render body()}</div>
		</div>
	</div>
{/snippet}

{#snippet developer()}
	<a
		href="https://seanmorley.com"
		target="_blank"
		rel="noopener noreferrer"
		class="link link-primary">Sean Morley</a
	>
{/snippet}

{#snippet license()}
	© {copyrightYear} Sean Morley. {$t('about.license')}
	<a
		href="https://github.com/seanmorley15/AdventureLog/blob/main/LICENSE"
		target="_blank"
		rel="noopener noreferrer"
		class="link whitespace-nowrap link-primary">{$t('about.view_license')}</a
	>
{/snippet}

{#snippet attributions()}
	{#if integrations}
		{@const google = integrations.google_maps}
		{@const photon = integrations.photon}
		{$t('about.nominatim_1')}
		<a
			href={photon
				? 'https://github.com/komoot/photon'
				: google
					? 'https://developers.google.com/maps/terms'
					: 'https://operations.osmfoundation.org/policies/nominatim/'}
			target="_blank"
			rel="noopener noreferrer"
			class="link link-primary"
			>{photon
				? 'Photon (OpenStreetMap)'
				: google
					? 'Google Maps Platform'
					: 'OpenStreetMap Nominatim'}</a
		>.
	{:else}
		{$t('about.generic_attributions')}
	{/if}
	{$t('about.other_attributions')}
	<span class="mt-1 block">
		{$t('about.map_data')}
		{#each mapCredits as credit, index (credit.href)}{index > 0 ? ', ' : ''}<a
				href={credit.href}
				target="_blank"
				rel="noopener noreferrer"
				class="link link-primary">{credit.name}</a
			>{/each}.
	</span>
{/snippet}

<AppDialog icon={InformationIcon} title={$t('navbar.about')} onClose={() => dispatch('close')}>
	<div class="space-y-5">
		<div
			class="cover relative overflow-hidden rounded-box border border-base-300 px-4 pt-6 pb-20 text-center"
		>
			<svg
				viewBox="0 0 600 90"
				preserveAspectRatio="none"
				class="absolute inset-x-0 bottom-0 h-20 w-full text-primary"
				fill="currentColor"
				aria-hidden="true"
			>
				<path
					opacity="0.18"
					d="M0 52 C40 46 70 26 110 28 C150 30 170 46 210 40 C250 34 275 6 312 8 C350 10 372 36 410 34 C450 32 474 16 510 20 C545 24 570 40 600 44 V90 H0 Z"
				/>
				<path
					opacity="0.3"
					d="M0 70 C50 66 86 46 130 50 C176 54 204 70 250 64 C300 57 336 34 386 40 C432 46 456 66 502 62 C544 58 570 52 600 56 V90 H0 Z"
				/>
				<path opacity="0.45" d="M0 82 C90 72 170 80 260 78 C370 75 470 66 600 76 V90 H0 Z" />
			</svg>
			<div class="relative">
				<img src="/favicon.png" alt="" class="mx-auto h-16 w-16" />
				<p class="mt-2 text-3xl font-bold text-primary">{appTitle}</p>
				<p class="text-xl font-semibold text-secondary">{appCodename}</p>
				<div class="mt-3 flex flex-wrap items-center justify-center gap-x-4 gap-y-2">
					<button
						type="button"
						class="btn bg-base-100 font-mono font-medium tabular-nums btn-sm"
						title={$t('about.copy_version')}
						aria-label="{$t('about.copy_version')}: {appVersion}"
						onclick={copyVersion}
					>
						{appVersion}
						{#if versionCopied}<CheckIcon class="h-4 w-4 text-success" />
						{:else}<ContentCopyIcon class="h-4 w-4 text-base-content/60" />{/if}
					</button>
					<a
						href={versionChangelog}
						target="_blank"
						rel="noopener noreferrer"
						class="inline-flex items-center gap-1 text-sm font-medium link link-primary"
					>
						{$t('about.view_changelog')}
						<OpenInNewIcon class="h-4 w-4" />
					</a>
				</div>
			</div>
		</div>

		<div class="grid grid-cols-2 gap-2 sm:grid-cols-4">
			{#each links as link (link.href)}
				<a
					href={link.href}
					target="_blank"
					rel="noopener noreferrer"
					class="flex items-center gap-2 rounded-xl border border-base-300 p-3 text-sm font-medium transition-colors hover:border-primary/40 hover:bg-base-200 sm:flex-col"
				>
					<link.icon class="h-5 w-5 shrink-0 text-primary" />
					{$t(link.label)}
				</a>
			{/each}
		</div>

		<div class="divide-y divide-base-300">
			{@render row(AccountIcon, $t('about.developer'), developer)}
			{@render row(ScaleBalance, $t('about.license_info'), license)}
			{@render row(MapSearch, $t('about.attributions'), attributions)}
		</div>

		<p class="text-center text-sm text-base-content/70">
			{$t('about.thank_you')}
			<span class="block">
				{#each madeWith as part, index (index)}{#if index > 0}<HeartIcon
							class="inline h-4 w-4 align-text-bottom text-error"
						/>{/if}{part}{/each}
			</span>
		</p>
	</div>
</AppDialog>

<style>
	/* First light over the hills, soft enough for every theme. */
	.cover {
		background-image: linear-gradient(
			to bottom,
			light-dark(oklch(82% 0.07 225 / 0.35), oklch(60% 0.08 225 / 0.2)),
			light-dark(oklch(88% 0.1 80 / 0.4), oklch(75% 0.1 70 / 0.18))
		);
	}
</style>
