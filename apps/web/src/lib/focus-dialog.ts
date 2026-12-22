// For `onOpenAutoFocus` of a DialogContent: puts the keyboard focus on the dialog itself. Radix
// would put it on the first field or button.
export function focusDialogItself(event: Event) {
  event.preventDefault()
  if (event.currentTarget instanceof HTMLElement) event.currentTarget.focus()
}
