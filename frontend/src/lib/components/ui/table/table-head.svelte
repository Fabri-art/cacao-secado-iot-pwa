<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { HTMLThAttributes } from 'svelte/elements';
	import { cn } from '$lib/utils';

	interface Props extends HTMLThAttributes {
		children?: Snippet;
	}

	let { class: className, children, ...restProps }: Props = $props();
</script>

<th
	data-slot="table-head"
	class={cn(
		'h-10 px-3 text-left align-middle text-xs font-semibold uppercase tracking-wider text-zinc-500 whitespace-nowrap',
		className
	)}
	{...restProps}
>
	{@render children?.()}
</th>
