<!-- For a place without a photo of its own: free photos taken close to it. They may show something else, so they say what they are, and one only counts once it is picked. -->
<script lang="ts">
	import { t } from 'svelte-i18n';
	import { placeContentImage } from '#lib/images.js';
	import { photosTakenNear, type NearbyPhoto } from '#lib/map/places.js';
	import type { PhotoCredit } from '#lib/types.js';
	import CheckIcon from '~icons/mdi/check';
	import ImageDisplayModal from '../ImageDisplayModal.svelte';
	import PhotoCredits from './PhotoCredits.svelte';

	interface Props {
		lat: number;
		lng: number;
		/** The photos the place has now, with the ones picked here. */
		photos: string[];
		/** The place is still being looked up, and may turn out to have photos. */
		wait?: boolean;
		onpick: (picked: { photos: string[]; photo_credits: Record<string, PhotoCredit> }) => void;
	}

	let { lat, lng, photos, wait = false, onpick }: Props = $props();

	const point = $derived(`lat=${lat}&lon=${lng}`);
	let found: { point: string; photos: NearbyPhoto[] } = $state.raw({ point: '', photos: [] });
	const nearby = $derived(found.point === point ? found.photos : []);
	const credits = $derived(Object.fromEntries(nearby.map((near) => [near.url, near.credit])));
	const offered = $derived(!wait && photos.every((url) => nearby.some((near) => near.url === url)));

	let previewed: number | null = $state(null);
	const missing = $derived(!wait && !photos.length && found.point !== point);

	$effect(() => {
		if (!missing) return;
		const asked = point;
		void photosTakenNear(asked).then((photos) => {
			if (asked === point) found = { point, photos };
		});
	});

	function toggle(url: string) {
		const picked = photos.includes(url) ? photos.filter((one) => one !== url) : [...photos, url];
		onpick({ photos: picked, photo_credits: credits });
	}
</script>

{#if offered && nearby.length}
	<section>
		<h3 class="text-xs text-base-content/70">
			<span class="font-semibold text-base-content">{$t('images.nearby')}</span>
			· {$t('images.nearby_hint')}
		</h3>
		<div class="mt-2 grid grid-cols-4 gap-2">
			{#each nearby as near, i (near.url)}
				{@const picked = photos.includes(near.url)}
				<div
					class={[
						'relative aspect-square overflow-hidden rounded-lg border border-base-300 bg-base-200 ring-primary hover:ring-2',
						picked && 'ring-2'
					]}
				>
					<button
						type="button"
						class="h-full w-full cursor-zoom-in"
						aria-label={near.title}
						title={near.title}
						onclick={() => (previewed = i)}
					>
						<img src={near.url} alt="" loading="lazy" class="h-full w-full object-cover" />
					</button>
					<button
						type="button"
						class={[
							'absolute end-1 top-1 grid h-6 w-6 cursor-pointer place-items-center rounded-full border-2 border-white shadow-sm',
							picked ? 'bg-primary text-primary-content' : 'bg-black/35 hover:bg-black/60'
						]}
						aria-pressed={picked}
						aria-label="{$t('images.use')}: {near.title}"
						title={$t('images.use')}
						onclick={() => toggle(near.url)}
					>
						{#if picked}<CheckIcon class="h-4 w-4" />{/if}
					</button>
				</div>
			{/each}
		</div>
		<PhotoCredits credits={nearby.map((near) => near.credit)} class="mt-1.5" />
	</section>

	{#if previewed !== null}
		<ImageDisplayModal
			images={nearby.map((near) => placeContentImage(near.url, near.url, false, credits))}
			initialIndex={previewed}
			name={$t('images.nearby')}
			location={$t('images.nearby_hint')}
			on:close={() => (previewed = null)}
		>
			{#snippet action(image)}
				{@const picked = photos.includes(image.id)}
				<button
					type="button"
					class={['btn btn-sm max-sm:w-full', picked ? 'btn-primary' : 'btn-outline']}
					aria-pressed={picked}
					onclick={() => toggle(image.id)}
				>
					{#if picked}<CheckIcon class="h-4 w-4" />{/if}
					{$t('images.use')}
				</button>
			{/snippet}
		</ImageDisplayModal>
	{/if}
{/if}
