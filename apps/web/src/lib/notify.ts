// The messages that pop up in a corner of the screen (toasts) after an action.
// Use them for what happened: "Name saved." or "We could not send the email."
// A rule the user must fix in a form stays under the field, so it is still there while
// they fix it.
import { toast } from 'sonner'

// A success message goes away by itself (sonner's default time is a few seconds).
export function notifySuccess(message: string) {
  toast.success(message)
}

// An error stays until the user closes it, so it is not missed. The message is also the
// toast's id, so pressing the same button again replaces the toast instead of piling up.
export function notifyError(message: string) {
  toast.error(message, { id: message, duration: Infinity, closeButton: true })
}
