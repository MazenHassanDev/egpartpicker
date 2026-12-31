import { useSyncExternalStore } from 'react'
import type { Build, Category } from './api'
import { allowsSeveral, CATEGORIES } from './catalog'

/** The ids of the Products in the visitor's Build. The same storage drive may be there twice. */
export type Chosen = Partial<Record<Exclude<Category, 'storage'>, number>> & { storage?: number[] }

export const idsIn = (chosen: Chosen, category: Category): number[] =>
  [chosen[category] ?? []].flat()

export const isEmpty = (chosen: Chosen) =>
  CATEGORIES.every((category) => idsIn(chosen, category).length === 0)

/** Whether two Builds have the same Products. The order of storage drives does not matter. */
export const isSame = (one: Chosen, other: Chosen) =>
  CATEGORIES.every(
    (category) =>
      String(idsIn(one, category).toSorted()) === String(idsIn(other, category).toSorted()),
  )

/** The ids of a Build's Products, without those that no longer exist. */
export const chosenIn = ({ parts }: Build): Chosen =>
  Object.fromEntries(
    CATEGORIES.flatMap((category) => {
      const ids = [parts[category]].flat().flatMap((product) => product?.id ?? [])
      return ids.length ? [[category, allowsSeveral(category) ? ids : ids[0]]] : []
    }),
  )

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
      CATEGORIES.flatMap((category) => {
        const ids = [value?.[category]].flat().filter(Number.isSafeInteger)
        return ids.length ? [[category, allowsSeveral(category) ? ids : ids[0]]] : []
      }),
    )
  } catch {
    return {}
  }
}

/** Puts a Product in the Build: one more storage drive, or in place of any other category's. */
export function add(category: Category, id: number) {
  save((chosen) =>
    allowsSeveral(category)
      ? { ...chosen, storage: [...idsIn(chosen, category), id] }
      : { ...chosen, [category]: id },
  )
}

/** Takes a Product out of the Build. If a storage drive is there twice, one stays. */
export function remove(category: Category, id: number) {
  save((chosen) => {
    const ids = idsIn(chosen, category)
    const position = ids.indexOf(id)
    const kept = ids.filter((_, index) => index !== position)
    return { ...chosen, [category]: allowsSeveral(category) ? kept : kept[0] }
  })
}

/** Makes this the visitor's Build, instead of the one they had. */
export function replaceWith(chosen: Chosen) {
  save(() => chosen)
}

function save(change: (chosen: Chosen) => Chosen) {
  // Read again rather than reusing what is on screen: another tab may have changed it.
  const saved = JSON.stringify(change(parse(read())))
  try {
    localStorage.setItem(KEY, saved)
    unsaved = null
  } catch {
    unsaved = saved
  }
  listeners.forEach((listener) => listener())
}

export const useChosen = () => parse(useSyncExternalStore(subscribe, read))
