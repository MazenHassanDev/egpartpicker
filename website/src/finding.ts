import { useSearchParams } from 'react-router'
import type { Category, Offer, Product, SpecName } from './api'
import { CATALOG, doesNotApply, type Filter, fullName, specOf } from './catalog'

/** Asks for the Products whose spec is not known. */
export const NOT_KNOWN = 'unknown'

/**
 * What the visitor is looking for in a category. Kept in the address, so that it survives a
 * refresh, a visit to a Product and back, and being sent to someone else.
 */
export function useFinding(category: Category) {
  const [query, setQuery] = useSearchParams()
  const asked = CATALOG[category].filters.flatMap((filter) => {
    const wanted = query.get(filter.spec)
    return wanted && makesSense(filter, wanted) ? [{ filter, wanted }] : []
  })
  const search = query.get('q') ?? ''
  const byPrice = query.get('sort') === 'price'

  /** An empty value takes the parameter away. */
  function set(name: 'q' | 'sort' | SpecName, value: string) {
    const next = new URLSearchParams(query)
    if (value) next.set(name, value)
    else next.delete(name)
    // Replaced, so that going back leaves the category rather than undoing one letter.
    setQuery(next, { replace: true })
  }

  return {
    search,
    byPrice,
    isNarrowed: search.trim() !== '' || asked.length > 0,
    wantedOf: (spec: SpecName) => asked.find(({ filter }) => filter.spec === spec)?.wanted ?? '',
    set,
    /** Keeps the order. */
    clear: () => setQuery(byPrice ? { sort: 'price' } : {}, { replace: true }),
    /** The Products that match everything, in the order asked for. */
    find(products: Product[]) {
      const words = search.toLowerCase().split(/\s+/)
      const found = products.filter((product) => {
        const name = fullName(product).toLowerCase()
        return (
          words.every((word) => name.includes(word)) &&
          asked.every(({ filter, wanted }) => matches(product, filter, wanted))
        )
      })
      return byPrice ? found.sort((one, other) => priceOf(one) - priceOf(other)) : found
    },
  }
}

const isNumber = (wanted: string) => wanted.trim() !== '' && Number.isFinite(Number(wanted))

/** Whether the address asks for something this filter can compare with. Anyone can edit it. */
const makesSense = ({ keeps }: Filter, wanted: string) =>
  keeps === 'equal' || wanted === NOT_KNOWN || isNumber(wanted)

function matches(product: Product, { spec, keeps }: Filter, wanted: string) {
  const value = specOf(product, spec)
  if (wanted === NOT_KNOWN) return value === null && !doesNotApply(product, spec)
  if (value === null) return false
  if (keeps === 'at_least') return Number(value) >= Number(wanted)
  if (keeps === 'at_most') return Number(value) <= Number(wanted)
  return [value].flat().some((each) => String(each) === wanted)
}

/** What a filter offers: every value that these Products have, in order. */
export function choicesFor(products: Product[], { spec }: Filter) {
  const values = products.flatMap((product) => specOf(product, spec) ?? [])
  return {
    values: [...new Set(values)].sort((one, other) =>
      typeof one === 'number' && typeof other === 'number'
        ? one - other
        : String(one).localeCompare(String(other), undefined, { numeric: true }),
    ),
    someNotKnown: products.some(
      (product) => specOf(product, spec) === null && !doesNotApply(product, spec),
    ),
  }
}

/** The cheapest Offer in stock. The API lists those in stock first, then the cheapest. */
export const cheapestOffer = (product: Product): Offer | null =>
  product.offers.find((offer) => offer.in_stock && offer.price_egp !== null) ?? null

/** For sorting, so without a price it comes after every other. */
const priceOf = (product: Product) => Number(cheapestOffer(product)?.price_egp ?? Number.MAX_VALUE)
