import { toast } from 'svelte-sonner';

export type Tone = 'success' | 'info' | 'warn' | 'error';

/** The one way the app tells the user what just happened. */
export function notify(tone: Tone, text: string, description?: string) {
	const show = { success: toast.success, info: toast.info, warn: toast.warning, error: toast.error }[tone];
	show(text, { description });
}
