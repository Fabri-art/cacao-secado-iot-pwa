<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { HTMLAttributes } from 'svelte/elements';
	import { cn } from '$lib/utils';

	interface Props extends HTMLAttributes<HTMLTableSectionElement> {
		children?: Snippet;
	}

	let { class: className, children, ...restProps }: Props = $props();
</script>

<thead data-slot="table-header" class={cn('[&_tr]:border-b border-zinc-200', className)} {...restProps}>
	{@render children?.()}
</thead>
