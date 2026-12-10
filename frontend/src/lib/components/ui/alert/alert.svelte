<script lang="ts" module>
	import { tv, type VariantProps } from 'tailwind-variants';

	export const alertVariants = tv({
		base: 'relative w-full rounded-xl border p-4 text-sm flex gap-3 items-start',
		variants: {
			variant: {
				default: 'border-slate-200 bg-white text-slate-900',
				success: 'border-emerald-300 bg-emerald-50 text-emerald-950',
				warning: 'border-amber-300 bg-amber-50 text-amber-950',
				destructive: 'border-red-400 bg-red-50 text-red-950'
			}
		},
		defaultVariants: {
			variant: 'default'
		}
	});

	export type AlertVariant = VariantProps<typeof alertVariants>['variant'];
</script>

<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { HTMLAttributes } from 'svelte/elements';
	import { cn } from '$lib/utils';

	interface Props extends HTMLAttributes<HTMLDivElement> {
		variant?: AlertVariant;
		children?: Snippet;
	}

	let { class: className, variant = 'default', children, ...restProps }: Props = $props();
</script>

<div
	data-slot="alert"
	role="alert"
	class={cn(alertVariants({ variant }), className)}
	{...restProps}
>
	{@render children?.()}
</div>
