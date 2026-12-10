<script lang="ts">
	import type { HTMLAttributes } from 'svelte/elements';
	import { cn } from '$lib/utils';

	interface Props extends HTMLAttributes<HTMLDivElement> {
		value?: number | null;
		max?: number;
		indicatorClass?: string;
	}

	let {
		value = 0,
		max = 100,
		class: className,
		indicatorClass,
		...restProps
	}: Props = $props();

	let pct = $derived(
		value === null || value === undefined || Number.isNaN(value)
			? 0
			: Math.max(0, Math.min(100, (value / max) * 100))
	);
</script>

<div
	data-slot="progress"
	role="progressbar"
	aria-valuemin={0}
	aria-valuemax={max}
	aria-valuenow={Math.round(pct)}
	class={cn('relative h-2.5 w-full overflow-hidden rounded-full bg-zinc-200', className)}
	{...restProps}
>
	<div
		data-slot="progress-indicator"
		class={cn('h-full rounded-full bg-zinc-900 transition-all duration-300', indicatorClass)}
		style={`width: ${pct}%`}
	></div>
</div>
