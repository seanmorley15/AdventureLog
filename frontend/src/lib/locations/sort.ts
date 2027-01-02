/** The direction a sort field starts in: names run A to Z, everything else newest or highest first. */
export function defaultSortDirection(field: string): 'asc' | 'desc' {
	return field === 'name' ? 'asc' : 'desc';
}
