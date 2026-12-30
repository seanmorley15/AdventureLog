<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { ContentImage } from '#lib/types.js';
	import DetailBanner from './DetailBanner.svelte';
	import { t } from 'svelte-i18n';
	import ImagePlus from '~icons/mdi/image-plus';
	import Star from '~icons/mdi/star';
	import StarOutline from '~icons/mdi/star-outline';

	interface Props {
		title: string;
		/** Shown in a tile before the title, e.g. a category or type emoji. */
		emoji?: string | null;
		/** 0–5. Omit to hide. */
		rating?: number | null;
		/** When the rating is an average of rated visits, how many: shown as "4.3 · 3 visits". */
		visitCount?: number;
		images?: ContentImage[];
		onOpenImage?: (index: number) => void;
		/** For those who may add one: a button while there is no photo. */
		onAddPhotos?: () => void;
		/** Badges under the title. */
		chips?: Snippet;
		/** Buttons on the right (Edit, Share, …). */
		actions?: Snippet;
		/** Extra line under the chips, e.g. a short address. */
		meta?: Snippet;
	}

	let {
		title,
		emoji = null,
		rating = null,
		visitCount = 0,
		images = [],
		onOpenImage,
		onAddPhotos,
		chips,
		actions,
		meta
	}: Props = $props();
</script>

<header class="relative border-b border-base-300 bg-base-100">
	{#if images.length > 0}
		<DetailBanner {images} name={title} onOpen={onOpenImage} />
	{:else}
		<div class="contours absolute inset-0" aria-hidden="true"></div>
	{/if}
	<div class="relative mx-auto max-w-7xl px-4 py-4 sm:px-6">
		<!-- The buttons sit on the right where there is room, and drop below the title where there is not:
		     on a phone, and in the panel over a list, however wide the window is. -->
		<div class="flex flex-wrap items-start gap-3 sm:gap-4">
			<div class="flex min-w-0 flex-1 basis-80 items-start gap-3 sm:gap-4">
				{#if emoji}
					<div
						class="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-2xl"
						aria-hidden="true"
					>
						{emoji}
					</div>
				{/if}
				<div class="min-w-0 flex-1">
					<h1 class="break-words text-2xl font-bold leading-tight sm:text-3xl">{title}</h1>
					{#if rating !== null && rating !== undefined}
						<div class="mt-1 flex items-center gap-0.5 text-warning" aria-label={`${rating}/5`}>
							{#each [1, 2, 3, 4, 5] as star}
								{#if star <= Math.round(rating)}
									<Star class="h-4 w-4" />
								{:else}
									<StarOutline class="h-4 w-4 opacity-50" />
								{/if}
							{/each}
							<!-- The stars say it; only an average needs its number. -->
							{#if visitCount > 1}
								<span class="ms-1 text-xs text-base-content/70">
									{rating} · {$t('visits.rated_visits', { values: { count: visitCount } })}
								</span>
							{/if}
						</div>
					{/if}
					{#if chips}
						<!-- Long values (an address) wrap inside their badge instead of overflowing. -->
						<div
							class="mt-2 flex flex-wrap items-center gap-2 [&_.badge]:h-auto [&_.badge]:max-w-full [&_.badge]:whitespace-normal [&_.badge]:py-1 [&_.badge]:text-start"
						>
							{@render chips()}
						</div>
					{/if}
					{@render meta?.()}
				</div>
			</div>
			{#if actions}
				<div class="flex max-w-full shrink-0 flex-wrap items-center gap-2">
					{#if onAddPhotos && images.length === 0}
						<button type="button" class="btn btn-outline btn-sm gap-2" onclick={onAddPhotos}>
							<ImagePlus class="h-4 w-4" />
							{$t('visits.add_photos')}
						</button>
					{/if}
					{@render actions()}
				</div>
			{/if}
		</div>
	</div>
</header>
