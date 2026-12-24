const VIEWPORT_PADDING = 8;
const PAGE_EDGE_SLACK = 32;
const DEFAULT_MENU_HEIGHT = 320;

function isOverflowYScrollable(style: CSSStyleDeclaration): boolean {
	const overflowY = style.overflowY;
	return overflowY === 'auto' || overflowY === 'scroll' || overflowY === 'overlay';
}

function viewportHeight(): number {
	return window.visualViewport?.height ?? window.innerHeight;
}

/**
 * Nearest ancestor that actually scrolls. Skip body: this app sets
 * `body { overflow: hidden }` and scrolls `html` / nested drawers instead.
 */
function nearestYScroller(anchor: HTMLElement): HTMLElement | 'window' {
	let node: HTMLElement | null = anchor.parentElement;
	while (node && node !== document.body && node !== document.documentElement) {
		const style = getComputedStyle(node);
		if (isOverflowYScrollable(style) && node.scrollHeight > node.clientHeight + 1) {
			return node;
		}
		node = node.parentElement;
	}
	return 'window';
}

/** How far the user can still scroll down — not leftover layout under the trigger. */
function remainingScrollBelow(anchor: HTMLElement): number {
	const scroller = nearestYScroller(anchor);
	if (scroller !== 'window') {
		return Math.max(0, scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight);
	}

	const html = document.documentElement;
	const body = document.body;
	const top = window.scrollY || html.scrollTop;
	const htmlRemaining = html.scrollHeight - top - html.clientHeight;
	// body is overflow:hidden; its box still tracks page length and moves with window scroll
	const bodyRemaining = body.getBoundingClientRect().bottom - window.innerHeight;
	return Math.max(0, htmlRemaining, bodyRemaining);
}

function remainingScrollAbove(anchor: HTMLElement): number {
	const scroller = nearestYScroller(anchor);
	if (scroller !== 'window') return scroller.scrollTop;
	const html = document.documentElement;
	const body = document.body;
	return Math.max(0, window.scrollY || html.scrollTop, -body.getBoundingClientRect().top);
}

function menuHeight(anchor: HTMLElement, fallbackHeight: number): number {
	const content = anchor.querySelector('.dropdown-content') as HTMLElement | null;
	if (content && content.scrollHeight > 0) return content.scrollHeight;
	return fallbackHeight;
}

/**
 * Flip a downward menu upward only when the user cannot scroll further down.
 * Viewport clipping alone is not enough if the page can still move.
 */
export function shouldFlipDropdownUp(
	anchor: HTMLElement | null | undefined,
	fallbackHeight = DEFAULT_MENU_HEIGHT
): boolean {
	if (!anchor || typeof window === 'undefined') return false;

	if (remainingScrollBelow(anchor) > PAGE_EDGE_SLACK) return false;

	const rect = anchor.getBoundingClientRect();
	const spaceBelow = viewportHeight() - rect.bottom - VIEWPORT_PADDING;
	const spaceAbove = rect.top - VIEWPORT_PADDING;
	const needed = menuHeight(anchor, fallbackHeight);

	if (spaceBelow >= needed) return false;
	return spaceAbove > spaceBelow;
}

/**
 * Flip an upward menu downward only at the top of the page.
 */
export function shouldFlipDropdownDown(
	anchor: HTMLElement | null | undefined,
	fallbackHeight = DEFAULT_MENU_HEIGHT
): boolean {
	if (!anchor || typeof window === 'undefined') return false;

	if (remainingScrollAbove(anchor) > PAGE_EDGE_SLACK) return false;

	const rect = anchor.getBoundingClientRect();
	const spaceAbove = rect.top - VIEWPORT_PADDING;
	const spaceBelow = viewportHeight() - rect.bottom - VIEWPORT_PADDING;
	const needed = menuHeight(anchor, fallbackHeight);

	if (spaceAbove >= needed) return false;
	return spaceBelow > spaceAbove;
}

export function applyDropdownFlip(
	anchor: HTMLElement | null | undefined,
	fallbackHeight = DEFAULT_MENU_HEIGHT
) {
	if (!anchor) return;
	anchor.classList.toggle('dropdown-top', shouldFlipDropdownUp(anchor, fallbackHeight));
}

function popoverBounds(trigger: HTMLElement): { top: number; bottom: number } {
	const viewportTop = 0;
	const viewportBottom = viewportHeight();
	const clip = trigger.closest('.modal-box, dialog.modal') as HTMLElement | null;
	if (!clip) return { top: viewportTop, bottom: viewportBottom };

	const rect = clip.getBoundingClientRect();
	return {
		top: Math.max(viewportTop, rect.top),
		bottom: Math.min(viewportBottom, rect.bottom)
	};
}

/** Flip a popover above its trigger when it would clip the viewport or modal. */
export function shouldFlipPopoverUp(
	trigger: HTMLElement | null | undefined,
	popover?: HTMLElement | null,
	fallbackHeight = DEFAULT_MENU_HEIGHT
): boolean {
	if (!trigger || typeof window === 'undefined') return false;

	const triggerRect = trigger.getBoundingClientRect();
	const needed = Math.max(popover?.offsetHeight || 0, fallbackHeight);
	const bounds = popoverBounds(trigger);
	const spaceBelow = bounds.bottom - triggerRect.bottom - VIEWPORT_PADDING;
	const spaceAbove = triggerRect.top - bounds.top - VIEWPORT_PADDING;

	if (spaceBelow >= needed) return false;
	return spaceAbove > spaceBelow;
}

export function attachPopoverFlip(
	popover: HTMLElement,
	getTrigger: () => HTMLElement | null | undefined,
	fallbackHeight = DEFAULT_MENU_HEIGHT
): () => void {
	const apply = () => {
		popover.classList.toggle(
			'dropdown-top',
			shouldFlipPopoverUp(getTrigger(), popover, fallbackHeight)
		);
	};
	const onToggle = (event: Event) => {
		if ((event as ToggleEvent).newState !== 'open') return;
		apply();
		requestAnimationFrame(apply);
	};
	popover.addEventListener('toggle', onToggle);
	return () => popover.removeEventListener('toggle', onToggle);
}

/**
 * Svelte action for a focus-driven dropdown's menu: once an item is chosen the menu closes instead
 * of staying open over the page, and focus goes back to the menu's trigger (not to the page), so
 * the keyboard keeps its place. `dropdown-close` holds the menu shut while the trigger has focus;
 * it lifts when the trigger is pressed again or focus leaves the dropdown.
 */
export function closeMenuAfterAction(menu: HTMLElement) {
	const dropdown = menu.closest<HTMLElement>('.dropdown');
	const trigger = dropdown?.querySelector<HTMLElement>(':scope > [tabindex="0"]');
	const reopen = () => dropdown?.classList.remove('dropdown-close');
	const onClick = (event: MouseEvent) => {
		if (!(event.target as HTMLElement | null)?.closest('button, a')) return;
		if (!dropdown || !trigger) {
			(document.activeElement as HTMLElement | null)?.blur();
			return;
		}
		dropdown.classList.add('dropdown-close');
		trigger.focus();
	};
	const onKeydown = (event: KeyboardEvent) => {
		if (event.key === 'Enter' || event.key === ' ') reopen();
	};
	const onFocusout = (event: FocusEvent) => {
		if (!dropdown?.contains(event.relatedTarget as Node | null)) reopen();
	};
	menu.addEventListener('click', onClick);
	// On 'click', not 'pointerdown': lifting it sooner gives the focused trigger daisyUI's
	// pointer-events: none mid-tap, and a touch screen then only blurs it.
	trigger?.addEventListener('click', reopen);
	trigger?.addEventListener('keydown', onKeydown);
	dropdown?.addEventListener('focusout', onFocusout);
	return {
		destroy: () => {
			menu.removeEventListener('click', onClick);
			trigger?.removeEventListener('click', reopen);
			trigger?.removeEventListener('keydown', onKeydown);
			dropdown?.removeEventListener('focusout', onFocusout);
		}
	};
}
