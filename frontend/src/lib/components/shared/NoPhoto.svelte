<!-- Where a photo would be, for something without one: its icon on a piece of map in its category's color. -->
<script lang="ts">
	import type { Component } from 'svelte';
	import MapPicture from './MapPicture.svelte';
	import ImageOutline from '~icons/mdi/image-outline';

	interface Props {
		/** An mdi icon component, or an emoji (e.g. a category's), which also picks the color. */
		icon?: string | Component<any> | null;
		/** Picks the piece of map, so that two cards side by side differ. */
		name?: string;
		/** A thumbnail: the icon alone, without its tile. */
		small?: boolean;
		/** The address of a map of where it is (`mapPictureUrl`), shown in place of the drawn piece. */
		map?: string;
	}

	let { icon = null, name = '', small = false, map = '' }: Props = $props();

	const COLORS = ['text-primary', 'text-secondary', 'text-accent', 'text-info', 'text-warning'];

	/** The same number for the same text, always. */
	function number(text: string): number {
		let sum = 0;
		for (const letter of text) sum = (sum * 31 + letter.codePointAt(0)!) % 9973;
		return sum;
	}

	const emoji = $derived(typeof icon === 'string' ? icon : '');
	const Icon = $derived(typeof icon === 'string' ? ImageOutline : (icon ?? ImageOutline));
	const piece = $derived(number(name));
</script>

{#snippet pattern()}
	<div class="absolute inset-0 bg-linear-to-br from-current/25 to-current/5"></div>
	<div class="map absolute inset-0" style:mask-position="{piece % 101}% {(piece * 7) % 101}%"></div>
{/snippet}

<div
	class="relative grid h-full w-full place-items-center overflow-hidden {COLORS[
		number(emoji) % COLORS.length
	]}"
	aria-hidden="true"
>
	{#if map}
		{#key map}
			<MapPicture src={map}>{@render pattern()}</MapPicture>
		{/key}
	{:else}
		{@render pattern()}
	{/if}
	<div
		class={[
			'relative grid place-items-center',
			!small && 'h-16 w-16 rounded-2xl bg-base-100/90 shadow-sm'
		]}
	>
		{#if !emoji}
			<Icon class={small ? 'h-6 w-6' : 'h-8 w-8'} />
		{:else}
			<span class="{small ? 'text-2xl' : 'text-4xl'} leading-none text-base-content select-none"
				>{emoji}</span
			>
		{/if}
	</div>
</div>

<style>
	.map {
		background-color: currentColor;
		opacity: 0.35;
		mask-image: url('../../assets/contours.svg');
		mask-size: 48rem auto;
	}
</style>
