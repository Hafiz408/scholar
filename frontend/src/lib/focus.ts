/**
 * Move focus to an element once the next render is on screen. Use it when the control the
 * student just pressed disappears or is disabled, which would otherwise drop keyboard focus.
 */
export function focusSoon(id: string) {
  setTimeout(() => document.getElementById(id)?.focus(), 50)
}
