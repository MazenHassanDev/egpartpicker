import { useEffect, useState } from 'react'
import type { Chosen } from './chosen'

/** A null spec is not known. */
type Specs<Name extends string> = Record<Name, SpecData>

export type SpecData = string | number | boolean | string[] | null

export type CpuSpec =
  | 'socket'
  | 'generation'
  | 'cores'
  | 'threads'
  | 'base_clock_mhz'
  | 'boost_clock_mhz'
  | 'tdp_watts'
  | 'integrated_graphics'
  | 'cooler_included'

export type MotherboardSpec =
  | 'socket'
  | 'motherboard_chipset'
  | 'form_factor'
  | 'memory_type'
  | 'memory_slots'
  | 'max_memory_gb'
  | 'm2_slots'
  | 'sata_ports'

export type CaseSpec =
  | 'largest_motherboard'
  | 'max_cooler_height_mm'
  /** Zero when the case is known to hold no radiator of that width. */
  | 'max_radiator_120_mm'
  | 'max_radiator_140_mm'

export type CoolerSpec = 'cooler_type' | 'sockets' | 'height_mm' | 'radiator_mm'

export type SpecName = CpuSpec | MotherboardSpec | CaseSpec | CoolerSpec

export type Outcome = 'compatible' | 'warning' | 'unknown' | 'incompatible'

export type Verdict = {
  outcome: Outcome
  values: Record<string, string | number | null>
} & (
  | { rule: 'cpu_socket'; reason: 'socket_match' | 'socket_mismatch' | 'socket_unknown' }
  | {
      rule: 'bios_support'
      reason:
        | 'bios_any_version'
        | 'bios_version_needed'
        | 'bios_update_may_be_needed'
        | 'bios_never_supports_cpu'
        | 'bios_support_unknown'
    }
  | {
      rule: 'motherboard_size'
      reason: 'motherboard_fits' | 'motherboard_too_large' | 'motherboard_size_unknown'
    }
  | {
      rule: 'cooler_socket'
      reason: 'cooler_supports_socket' | 'cooler_does_not_support_socket' | 'cooler_socket_unknown'
    }
  | {
      rule: 'cooler_size'
      reason:
        | 'cooler_height_fits'
        | 'cooler_too_tall'
        | 'cooler_height_unknown'
        | 'radiator_fits'
        | 'radiator_too_long'
        | 'no_place_for_radiator'
        | 'radiator_size_unknown'
        | 'cooler_type_unknown'
    }
)

/** Something the Build seems to lack. It does not change the Outcome. */
export type Reminder = 'no_cooler' | 'cooler_may_be_missing'

export type Compatibility = { outcome: Outcome; verdicts: Verdict[] }

/** One Retailer's price and stock, as they were at `checked_at`. */
export type Offer = {
  retailer: string
  /** In EGP, such as "3999.00". Null when an out-of-stock Listing shows no real price. */
  price_egp: string | null
  /** False when recent crawls did not find its Listing. It is then not in stock, and `url` may be dead. */
  available: boolean
  in_stock: boolean
  checked_at: string
  url: string
}

export type Product = {
  id: number
  manufacturer: string
  name: string
  part_number: string
  /** Those in stock first, then the cheapest. */
  offers: Offer[]
  /** With the rest of the Build. Only in lists, and null when there is nothing to compare with. */
  compatibility: Compatibility | null
} & (
  | { category: 'cpu'; specs: Specs<CpuSpec> }
  | { category: 'motherboard'; specs: Specs<MotherboardSpec> }
  | { category: 'case'; specs: Specs<CaseSpec> }
  | {
      category: 'cooler'
      /** An air cooler has a height, and a liquid cooler a radiator. */
      specs: Specs<Exclude<CoolerSpec, 'cooler_type'>> & { cooler_type: 'air' | 'liquid' | null }
    }
)

export type Category = Product['category']

/** What a Build costs, without delivery. */
export type BuildPrice = {
  /** In EGP, such as "11999.00". Null when no part has a price. */
  total_egp: string | null
  /** The one counted for each part: its cheapest in stock. Null when there is none. */
  offers: Record<Category, Offer | null>
  some_parts_unpriced: boolean
}

export type Build = {
  parts: Record<Category, Product | null>
  compatibility: Compatibility | null
  reminders: Reminder[]
  price: BuildPrice
}

type Result<Data> =
  | { status: 'loading' }
  | { status: 'loaded'; data: Data }
  | { status: 'not_found' }
  | { status: 'failed' }

async function load<Data>(path: string, signal: AbortSignal): Promise<Result<Data>> {
  try {
    const response = await fetch(path, { signal })
    if (response.status === 404) return { status: 'not_found' }
    if (!response.ok) return { status: 'failed' }
    return { status: 'loaded', data: await response.json() }
  } catch {
    return { status: 'failed' }
  }
}

function usePublicApi<Data>(path: string): Result<Data> {
  const [latest, setLatest] = useState<{ path: string; result: Result<Data> }>()

  useEffect(() => {
    const request = new AbortController()
    load<Data>(path, request.signal).then((result) => {
      if (!request.signal.aborted) setLatest({ path, result })
    })
    return () => request.abort()
  }, [path])

  return latest?.path === path ? latest.result : { status: 'loading' }
}

function withQuery(path: string, parameters: Record<string, string | number>) {
  const query = new URLSearchParams(
    Object.entries(parameters).map(([name, value]) => [name, String(value)]),
  )
  return query.size ? `${path}?${query}` : path
}

export function useProducts(category: Category, chosen: Chosen) {
  // The Build's own Product of this category would be replaced, so it plays no part.
  const { [category]: _, ...others } = chosen
  return usePublicApi<Product[]>(withQuery('/api/products', { category, ...others }))
}

export const useBuild = (chosen: Chosen) => usePublicApi<Build>(withQuery('/api/build', chosen))

export const useProduct = (id: string) =>
  usePublicApi<Product>(`/api/products/${encodeURIComponent(id)}`)
