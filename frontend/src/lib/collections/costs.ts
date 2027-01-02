import type { Collection } from '#lib/types.js';
import { DEFAULT_CURRENCY, formatMoney, toMoneyValue } from '#lib/money.js';
import { tripVisitsAt } from './plan';

export type CostCategory = 'lodging' | 'transportation' | 'location';

/** A location's cost is ``actual`` from its visits' costs, else ``expected`` from its price. */
export type CostKind = 'actual' | 'expected';

export type CostEntry = {
	currency: string;
	amount: number;
	category: CostCategory;
	kind?: CostKind;
};

export type TripCostLine = {
	locationId: string;
	amount: number;
	currency: string;
	kind: CostKind;
};

export type CurrencyBreakdown = {
	currency: string;
	total: number;
	formattedTotal: string;
	categories: Array<{
		category: CostCategory;
		kind?: CostKind;
		label: string;
		total: number;
		count: number;
		formattedTotal: string;
	}>;
};

/**
 * What each location of the collection cost (decision Q26): the sum of this trip's visit costs, per
 * currency, when any of them has one (``actual``); otherwise its price (``expected``). No conversion.
 */
export function tripCostLines(
	collection: Collection,
	fallbackCurrency: string = DEFAULT_CURRENCY
): TripCostLine[] {
	const lines: TripCostLine[] = [];
	for (const location of collection.locations ?? []) {
		const locationId = String(location.id);
		const spent = new Map<string, number>();
		for (const visit of tripVisitsAt(collection, location)) {
			const { amount, currency } = toMoneyValue(visit.cost, visit.cost_currency, fallbackCurrency);
			if (amount === null || !currency) continue;
			spent.set(currency, (spent.get(currency) ?? 0) + amount);
		}
		for (const [currency, amount] of spent) {
			lines.push({ locationId, amount, currency, kind: 'actual' });
		}
		if (spent.size) continue;
		const price = toMoneyValue(location.price, location.price_currency, fallbackCurrency);
		if (price.amount !== null && price.currency) {
			lines.push({ locationId, amount: price.amount, currency: price.currency, kind: 'expected' });
		}
	}
	return lines;
}

export function buildCostEntries(
	current: Collection | null,
	fallbackCurrency: string
): CostEntry[] {
	if (!current) return [];
	const entries: CostEntry[] = [];
	const fallback = fallbackCurrency || DEFAULT_CURRENCY;

	const push = (
		price: number | string | null | undefined,
		priceCurrency: string | null | undefined,
		category: CostCategory
	) => {
		const moneyValue = toMoneyValue(price, priceCurrency, fallback);
		if (moneyValue.amount === null || moneyValue.amount === undefined) return;
		entries.push({
			currency: moneyValue.currency || fallback,
			amount: moneyValue.amount,
			category
		});
	};

	for (const line of tripCostLines(current, fallback)) {
		entries.push({
			currency: line.currency,
			amount: line.amount,
			category: 'location',
			kind: line.kind
		});
	}
	for (const item of current.transportations ?? [])
		push(item.price, item.price_currency, 'transportation');
	for (const item of current.lodging ?? []) push(item.price, item.price_currency, 'lodging');

	return entries;
}

export function summarizeCostEntries(
	entries: CostEntry[],
	locale: string,
	labels: Record<CostCategory, string>
): CurrencyBreakdown[] {
	// A location's actual and expected costs are kept apart, so the view can say which is which.
	type Group = { category: CostCategory; kind?: CostKind; total: number; count: number };
	const currencyBuckets: Record<string, { total: number; categories: Record<string, Group> }> = {};

	for (const { currency, amount, category, kind } of entries) {
		if (amount === null || amount === undefined || Number.isNaN(amount)) continue;
		const safeCurrency = currency || DEFAULT_CURRENCY;
		currencyBuckets[safeCurrency] ??= { total: 0, categories: {} };

		const bucket = currencyBuckets[safeCurrency];
		bucket.total += amount;
		const group = (bucket.categories[`${category}:${kind ?? ''}`] ??= {
			category,
			kind,
			total: 0,
			count: 0
		});
		group.total += amount;
		group.count += 1;
	}

	const format = (value: number, currency: string) =>
		formatMoney({ amount: value, currency }, locale) || `${currency} ${value}`;

	return Object.entries(currencyBuckets)
		.map(([currency, data]) => ({
			currency,
			total: data.total,
			formattedTotal: format(data.total, currency),
			categories: Object.values(data.categories).map((group) => ({
				category: group.category,
				kind: group.kind,
				label: labels[group.category],
				total: group.total,
				count: group.count,
				formattedTotal: format(group.total, currency)
			}))
		}))
		.sort((a, b) => a.currency.localeCompare(b.currency));
}
