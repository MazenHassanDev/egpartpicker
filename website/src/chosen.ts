import { useSyncExternalStore } from 'react'
import type { Category } from './api'
import { CATEGORIES } from './catalog'

/** The ids of the Products in the visitor's Build. */
export type Chosen = Partial<Record<Category, number>>

const KEY = 'build'

// Kept in the browser so that a Build survives a reload and is shared between tabs.
// `unsaved` takes over when the browser refuses to store it.
let unsaved: string | null = null
const listeners = new Set<() => void>()

function read() {
  try {
    return unsaved ?? localStorage.getItem(KEY)
  } catch {
    return unsaved
  }
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  window.addEventListener('storage', listener)
  return () => {
    listeners.delete(listener)
    window.removeEventListener('storage', listener)
  }
}

function parse(saved: string | null): Chosen {
  try {
    const value = JSON.parse(saved ?? '{}')
    return Object.fromEntries(
      CATEGORIES.filter((category) => Number.isSafeInteger(value?.[category])).map((category) => [
        category,
        value[category],
      ]),
    )
  } catch {
    return {}
  }
}

/** Puts a Product in the Build, or empties the category's place when there is no id. */
export function choose(category: Category, id: number | undefined) {
  // Read again rather than reusing what is on screen: another tab may have changed it.
  const saved = JSON.stringify({ ...parse(read()), [category]: id })
  try {
    localStorage.setItem(KEY, saved)
    unsaved = null
  } catch {
    unsaved = saved
  }
  listeners.forEach((listener) => listener())
}

export const useChosen = () => parse(useSyncExternalStore(subscribe, read))
