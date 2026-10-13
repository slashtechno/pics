/** Keyboard-handling predicates shared by every screen that binds keys (the cull screen today, the guest viewer next). */

/** Controls that own Enter and Space themselves: a focused button must press, not trigger a shortcut. */
const ACTIVATES_ON_ENTER_SPACE =
	'button, a[href], summary, [role="button"], [role="switch"], [role="radio"], [role="menuitem"]';

export const isTyping = (t: EventTarget | null) =>
	t instanceof HTMLElement && (t.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(t.tagName));

/** Marks a button that is only a place to click (a tile, a filmstrip thumb): the cursor shortcuts own Enter and Space there. */
export const CURSOR_SURFACE = 'data-cursor-surface';

export const isControl = (t: EventTarget | null) => {
	const control = t instanceof Element ? t.closest(ACTIVATES_ON_ENTER_SPACE) : null;
	return control !== null && !control.hasAttribute(CURSOR_SURFACE);
};

/** Only moving should repeat while a key is held; a decision, toggle or apply is one press each. */
export const repeatsWhenHeld = (key: string) => key.startsWith('Arrow');

/** Whether a global shortcut handler should leave this keydown alone (typing, a focused control's own keys, a held non-arrow key). */
export function shouldIgnoreKey(e: KeyboardEvent): boolean {
	if (isTyping(e.target)) return true;
	if (e.repeat && !repeatsWhenHeld(e.key)) return true;
	return (e.key === 'Enter' || e.key === ' ') && isControl(e.target);
}

/** Modifier state a binding asks for: `mod` is cmd/ctrl. Alt is never ours. */
export type Mods = 'none' | 'shift' | 'mod';

/**
 * One keyboard shortcut. A screen lists its bindings once; the key handler and its help dialog both
 * read that list, so they cannot drift, and `duplicates` tests it for two bindings claiming one key.
 */
export type Binding<Ctx, Where extends string> = {
	/** `KeyboardEvent.key` values; single letters match either case. */
	keys: string[];
	mods?: Mods[]; // default: no modifier
	/** Where it applies; omitted means everywhere. */
	where?: Where;
	/** Fires again while the key is held (moving does; deciding must not). */
	repeat?: boolean;
	/** The help dialog's row. Bindings sharing a `label` are one row (← and → are listed together). */
	label: string;
	help: string;
	run: (ctx: Ctx, e: KeyboardEvent) => void;
};

const norm = (key: string) => (key.length === 1 ? key.toLowerCase() : key);
// ⌘⇧ combinations are the browser's ('other' matches no binding), so ⌘⇧Z is not ⌘Z.
const modsOf = (e: KeyboardEvent): Mods | 'other' => (e.metaKey || e.ctrlKey ? (e.shiftKey ? 'other' : 'mod') : e.shiftKey ? 'shift' : 'none');

/** The first binding for this keydown in `where`, or undefined when it is not ours (alt always isn't). */
export function findBinding<Ctx, W extends string>(
	bindings: Binding<Ctx, W>[],
	e: KeyboardEvent,
	where: W
): Binding<Ctx, W> | undefined {
	if (e.altKey) return;
	const key = norm(e.key);
	const mods = modsOf(e);
	const matches = (b: Binding<Ctx, W>, as: Mods | 'other') =>
		(b.where ?? where) === where && (b.mods ?? ['none']).some((m) => m === as) && b.keys.some((k) => norm(k) === key);
	const exact = bindings.find((b) => matches(b, mods));
	// Shift alone doesn't change a plain binding (`?` is a shifted key; so is Shift+X held a beat too long).
	return exact ?? (mods === 'shift' ? bindings.find((b) => matches(b, 'none')) : undefined);
}

/** Help rows, one per label, in table order. */
export function helpRows(bindings: Binding<never, string>[]): [label: string, help: string][] {
	const rows = new Map<string, string>();
	for (const b of bindings) if (!rows.has(b.label)) rows.set(b.label, b.help);
	return [...rows];
}

/** Keys claimed by more than one binding in the same place; empty when the table is sound. */
export function duplicates(bindings: Binding<never, string>[], places: string[]): string[] {
	const seen = new Map<string, string>();
	const clashes: string[] = [];
	for (const place of places)
		for (const b of bindings)
			if (!b.where || b.where === place)
				for (const mod of b.mods ?? ['none'])
					for (const k of b.keys) {
						const id = `${place}:${mod}:${norm(k)}`;
						if (seen.has(id)) clashes.push(id);
						seen.set(id, b.label);
					}
	return clashes;
}
