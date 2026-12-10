<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { HTMLAttributes } from 'svelte/elements';
	import { cn } from '$lib/utils';

	interface Props extends HTMLAttributes<HTMLTableSectionElement> {
		children?: Snippet;
	}

	let { class: className, children, ...restProps }: Props = $props();
</script>

<tbody
	data-slot="table-body"
	class={cn('[&_tr:last-child]:border-0 divide-y divide-zinc-100', className)}
	{...restProps}
>
	{@render children?.()}
</tbody>
