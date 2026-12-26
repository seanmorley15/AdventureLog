const CLOSE_AFTER_PX = 120;

/**
 * A bar at the top of a sheet that pulls it down, and far enough closes it. Spread `handlers` on
 * the bar and move the sheet down by `pulled` pixels.
 */
export class PullToClose {
	pulled = $state(0);
	#grabbedAt: number | null = null;
	#onclose: () => void;
	#enabled: () => boolean;

	constructor(onclose: () => void, enabled: () => boolean = () => true) {
		this.#onclose = onclose;
		this.#enabled = enabled;
	}

	#grab = (event: PointerEvent) => {
		if (!this.#enabled()) return;
		if (event.target instanceof Element && event.target.closest('a, button')) return;
		(event.currentTarget as HTMLElement).setPointerCapture(event.pointerId);
		this.#grabbedAt = event.clientY;
	};

	#pull = (event: PointerEvent) => {
		if (this.#grabbedAt !== null) this.pulled = Math.max(0, event.clientY - this.#grabbedAt);
	};

	#letGo = (event: PointerEvent) => {
		if (this.#grabbedAt === null) return;
		this.#grabbedAt = null;
		if (event.type === 'pointerup' && this.pulled > CLOSE_AFTER_PX) this.#onclose();
		else this.pulled = 0;
	};

	handlers = {
		onpointerdown: this.#grab,
		onpointermove: this.#pull,
		onpointerup: this.#letGo,
		onpointercancel: this.#letGo
	};
}
