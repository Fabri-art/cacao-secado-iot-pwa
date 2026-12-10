<script lang="ts">
	import { getContext, type Snippet } from 'svelte';
	import type { HTMLAttributes } from 'svelte/elements';
	import { cn } from '$lib/utils';
	import { TABS_CONTEXT_KEY, type TabsContext } from './tabs.svelte';

	interface Props extends HTMLAttributes<HTMLDivElement> {
		value: string;
		children?: Snippet;
	}

	let { value, class: className, children, ...restProps }: Props = $props();

	const ctx = getContext<TabsContext>(TABS_CONTEXT_KEY);
	let isActive = $derived(ctx.getValue() === value);
</script>

{#if isActive}
	<div
		data-slot="tabs-content"
		role="tabpanel"
		class={cn('focus-visible:outline-none', className)}
		{...restProps}
	>
		{@render children?.()}
	</div>
{/if}
