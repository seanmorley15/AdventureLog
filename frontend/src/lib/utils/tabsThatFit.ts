/**
 * How many tabs of a row fit in `room`, in order; the rest go in a "More" menu beside it. The menu's
 * button shows the open tab's name when that tab is inside, so then it needs that tab's width.
 */
export function tabsThatFit(
	widths: number[],
	active: number,
	room: number,
	moreWidth: number
): number {
	const fit = (space: number) => {
		let used = 0;
		const cut = widths.findIndex((width) => (used += width) > space);
		return cut < 0 ? widths.length : cut;
	};
	if (fit(room) === widths.length) return widths.length;
	const count = fit(room - moreWidth);
	return Math.max(1, active < count ? count : fit(room - Math.max(moreWidth, widths[active] ?? 0)));
}
