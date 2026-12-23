// Tells the card window that there is comment text it must not lose.
//
// The form marks itself with an attribute, and the window looks for it only when the user
// clicks outside or presses Escape. So nothing has to be kept in sync: when the form is gone,
// the mark is gone too.
const ATTRIBUTE = 'data-unsaved-comment'

// Put this on the form: <form {...unsavedMark(true)}>
export function unsavedMark(isUnsaved: boolean) {
  return { [ATTRIBUTE]: isUnsaved ? '' : undefined }
}

export function hasUnsavedComment() {
  return document.querySelector(`[${ATTRIBUTE}]`) !== null
}
