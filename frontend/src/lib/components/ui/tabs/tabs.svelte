<script lang="ts" module>
	export const TABS_CONTEXT_KEY = Symbol('shadcn-tabs');

	export interface TabsContext {
		getValue: () => string;
		setValue: (next: string) => void;
	}
</script>

<script lang="ts">
	import { setContext, type Snippet } from 'svelte';
	import type { HTMLAttributes } from 'svelte/elements';
	import { cn } from '$lib/utils';

	interface Props extends HTMLAttributes<HTMLDivElement> {
		value?: string;
		children?: Snippet;
	}

	let { value = $bindable(''), class: className, children, ...restProps }: Props = $props();

	setContext<TabsContext>(TABS_CONTEXT_KEY, {
		getValue: () => value,
		setValue: (next: string) => {
			value = next;
		}
	});
</script>

<div data-slot="tabs" class={cn('flex flex-col gap-3', className)} {...restProps}>
	{@render children?.()}
</div>
