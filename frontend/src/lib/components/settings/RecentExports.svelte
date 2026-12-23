<script lang="ts">
	import { onMount } from 'svelte';
	import { t, locale } from 'svelte-i18n';
	import { intlLocale } from '#lib/i18n-locales.js';
	import type { Job } from '#lib/jobs.js';

	const EXPORT_KINDS = ['account_export', 'collection_archive', 'collection_pdf'];

	let exports = $state<Job[]>([]);

	onMount(async () => {
		try {
			const res = await fetch('/api/jobs/');
			if (!res.ok) return;
			const jobs = (await res.json()) as Job[];
			// Only files that can still be downloaded.
			exports = jobs.filter(
				(job) =>
					EXPORT_KINDS.includes(job.kind) &&
					job.status === 'succeeded' &&
					job.download_url &&
					(!job.expires_at || Date.parse(job.expires_at) > Date.now())
			);
		} catch {
			// The list is a convenience: without it the page works as before.
		}
	});

	function day(value: string) {
		return new Date(value).toLocaleDateString(intlLocale($locale), {
			month: 'short',
			day: 'numeric',
			hour: 'numeric',
			minute: '2-digit'
		});
	}
</script>

{#if exports.length > 0}
	<div class="bg-base-200 rounded-xl p-6 mb-8">
		<h3 class="font-semibold mb-1">{$t('jobs.recent_exports')}</h3>
		<p class="text-sm text-base-content/70 mb-3">{$t('jobs.recent_exports_desc')}</p>
		<ul class="divide-y divide-base-300">
			{#each exports as job (job.id)}
				<li class="flex items-center justify-between gap-3 py-2">
					<div class="min-w-0">
						<p class="truncate text-sm font-medium">
							{job.filename || $t(`jobs.kind_${job.kind}`)}
						</p>
						<p class="text-xs text-base-content/60">
							{$t(`jobs.kind_${job.kind}`)}
							{#if job.expires_at}
								· {$t('jobs.expires_on', { values: { date: day(job.expires_at) } })}
							{/if}
						</p>
					</div>
					<a
						class="btn btn-sm btn-primary btn-outline"
						href={job.download_url}
						download={job.filename}
					>
						{$t('jobs.download')}
					</a>
				</li>
			{/each}
		</ul>
	</div>
{/if}
