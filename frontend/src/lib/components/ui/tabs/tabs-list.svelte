<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { HTMLAttributes } from 'svelte/elements';
	import { cn } from '$lib/utils';

	interface Props extends HTMLAttributes<HTMLDivElement> {
		children?: Snippet;
	}

	let { class: className, children, ...restProps }: Props = $props();
</script>

<div
	data-slot="tabs-list"
	role="tablist"
	class={cn(
		'inline-flex items-center justify-center rounded-xl bg-slate-100 p-1 text-slate-600 border border-slate-200',
		className
	)}
	{...restProps}
>
	{@render children?.()}
</div>
