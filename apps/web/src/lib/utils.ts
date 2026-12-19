import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'

// Builds one class string from several. Used by every UI component.
// - clsx: drops empty values, so cn('p-2', isBig && 'p-4') works.
// - twMerge: when two Tailwind classes clash (p-2 and p-4), the last one wins.
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}
