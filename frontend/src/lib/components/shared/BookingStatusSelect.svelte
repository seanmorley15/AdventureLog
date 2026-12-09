<script lang="ts">
	import { t } from 'svelte-i18n';
	import { BOOKING_STATUSES, type BookingStatus } from '#lib/collections/costs.js';

	interface Props {
		value: BookingStatus | null;
		id?: string;
	}

	let { value = $bindable(null), id = 'booking-status' }: Props = $props();
</script>

<div class="flex flex-col">
	<label class="field-label" for={id}>{$t('booking.status')}</label>
	<select
		{id}
		class="select bg-base-100/80 focus:bg-base-100 w-full"
		value={value ?? ''}
		onchange={(event) => {
			const next = event.currentTarget.value;
			value = next ? (next as BookingStatus) : null;
		}}
	>
		<option value="">{$t('booking.status_unset')}</option>
		{#each BOOKING_STATUSES as status (status)}
			<option value={status}>{$t(`booking.${status}`)}</option>
		{/each}
	</select>
</div>
