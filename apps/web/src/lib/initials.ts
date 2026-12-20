// The letters shown in a user's avatar circle (we use initials, not photos).
//
// - Two or more words: first letter of the first word + first letter of the last word.
//   "Hamza Naser" -> "HN"
// - One word: its first and last letter. "Sara" -> "SA"
// - Always capital letters. Extra spaces are ignored.
// A one-letter name ("A") gives "AA", and an empty name gives "" (no letters to show).
export function getInitials(displayName: string): string {
  const words = displayName.trim().split(/\s+/).filter(Boolean)
  const firstWord = words[0]
  const lastWord = words[words.length - 1]
  if (firstWord === undefined || lastWord === undefined) return ''

  const letters =
    words.length === 1
      ? firstWord.charAt(0) + firstWord.charAt(firstWord.length - 1)
      : firstWord.charAt(0) + lastWord.charAt(0)
  return letters.toUpperCase()
}
