<!-- The app is starting: a soft ridge line draws itself, runs off, and starts again. -->
<svg viewBox="0 0 240 72" class="w-56 max-w-full text-primary" fill="none" aria-hidden="true">
	<g stroke="currentColor" stroke-linecap="round" stroke-linejoin="round">
		<path
			class="ridge far"
			pathLength="1"
			stroke-width="2"
			d="M6 60 C24 58 34 40 46 38 C58 36 62 48 74 46 C90 43 104 24 120 26 C138 28 146 46 162 44 C176 42 184 30 196 34 C210 39 218 56 234 60"
		/>
		<path
			class="ridge"
			pathLength="1"
			stroke-width="3"
			d="M6 64 C30 62 44 52 58 44 C66 39 71 47 79 41 C92 31 101 10 112 9 C123 8 128 27 139 33 C147 37 152 30 160 35 C178 46 200 62 234 64"
		/>
	</g>
</svg>

<style>
	.ridge {
		opacity: 0.8;
	}
	.far {
		opacity: 0.3;
	}

	@media (prefers-reduced-motion: no-preference) {
		.ridge {
			/* The gap is longer than the line, so no dot shows at its ends. */
			stroke-dasharray: 1 1.2;
			animation: draw 2.4s ease-in-out infinite;
		}
		.far {
			animation-delay: 200ms;
			animation-fill-mode: backwards;
		}
	}
	/* Drawn from the left, held, then gone from the left. */
	@keyframes draw {
		0% {
			stroke-dashoffset: 1.1;
		}
		50%,
		60% {
			stroke-dashoffset: 0;
		}
		100% {
			stroke-dashoffset: -1.1;
		}
	}
</style>
