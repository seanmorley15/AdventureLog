<!-- Behind the greeting: soft hills under a sky in the color of the time of day. -->
<script lang="ts" module>
	export type DayPart = 'morning' | 'afternoon' | 'evening' | 'night';
</script>

<script lang="ts">
	let { part }: { part: DayPart } = $props();

	/** Percent from the left and the top, and the size in pixels. */
	const stars = [
		[46, 30, 2],
		[53, 14, 3],
		[59, 42, 2],
		[64, 20, 2],
		[70, 34, 3],
		[75, 12, 2],
		[87, 10, 2],
		[95, 14, 3]
	];
</script>

<div
	class="sky {part} pointer-events-none absolute inset-0 overflow-hidden rtl:-scale-x-100"
	aria-hidden="true"
>
	{#if part === 'night'}
		{#each stars as [left, top, size] (left)}
			<span
				class="absolute rounded-full bg-white/80"
				style="left: {left}%; top: {top}%; width: {size}px; height: {size}px"
			></span>
		{/each}
	{/if}
	<svg
		viewBox="0 0 1200 160"
		preserveAspectRatio="none"
		class="hills absolute inset-x-0 bottom-0 h-3/4 w-full text-primary"
		fill="currentColor"
	>
		<path
			opacity="0.16"
			d="M0 110 C90 96 150 52 230 56 C300 60 330 92 410 84 C500 74 570 18 660 24 C750 30 790 82 870 76 C950 70 1000 40 1070 50 C1130 58 1170 84 1200 92 V160 H0 Z"
		/>
		<path
			opacity="0.24"
			d="M0 142 C120 132 190 96 280 100 C370 104 430 136 520 124 C620 110 690 66 790 74 C880 82 930 124 1020 118 C1100 112 1150 100 1200 106 V160 H0 Z"
		/>
	</svg>
</div>

<style>
	/* A tint over the header's own color, so it suits every theme: light, then dark. */
	.sky {
		background-image: linear-gradient(to right, transparent 25%, var(--tint) 85%);
	}
	.morning {
		--tint: light-dark(oklch(85% 0.13 88 / 0.45), oklch(80% 0.11 88 / 0.22));
	}
	.afternoon {
		--tint: light-dark(oklch(80% 0.08 225 / 0.4), oklch(75% 0.08 225 / 0.22));
	}
	.evening {
		--tint: light-dark(oklch(76% 0.13 48 / 0.45), oklch(70% 0.12 48 / 0.25));
	}
	.night {
		--tint: light-dark(oklch(48% 0.08 215 / 0.5), oklch(45% 0.09 225 / 0.4));
	}
	/* Faint behind the greeting. */
	.hills {
		mask-image: linear-gradient(to right, rgb(0 0 0 / 0.1) 25%, #000 75%);
	}
</style>
