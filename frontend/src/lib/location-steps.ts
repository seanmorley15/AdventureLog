export type StepState = 'done' | 'current' | 'upcoming';

/**
 * State of each location-modal step (Quick start, Details, Media, Visits) from real data:
 * quick start is done once the modal moved past it, details once the location is saved,
 * media and visits once they hold something. The selected step is always "current".
 */
export function locationStepStates(
	selectedIndex: number,
	data: { saved: boolean; imageCount: number; visitCount: number }
): StepState[] {
	const done = [
		selectedIndex > 0 || data.saved,
		data.saved,
		data.imageCount > 0,
		data.visitCount > 0
	];
	return done.map((isDone, index) =>
		index === selectedIndex ? 'current' : isDone ? 'done' : 'upcoming'
	);
}
