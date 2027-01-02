import { useEffect, useState } from 'react'
import { allowsSeveral, CATEGORIES } from './catalog'
import { type Chosen, idsIn } from './chosen'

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

export type MemorySpec = 'memory_type' | 'modules' | 'capacity_gb' | 'speed_mts' | 'cas_latency'

export type GraphicsCardSpec = 'chipset' | 'memory_gb' | 'length_mm' | 'power_watts'

export type StorageSpec = 'storage_type' | 'connection' | 'capacity_gb'

export type PowerSupplySpec = 'capacity_watts'

export type CaseSpec =
  | 'largest_motherboard'
  | 'max_graphics_card_mm'
  | 'max_cooler_height_mm'
  /** Zero when the case is known to hold no radiator of that width. */
  | 'max_radiator_120_mm'
  | 'max_radiator_140_mm'

export type CoolerSpec = 'cooler_type' | 'sockets' | 'height_mm' | 'radiator_mm'

export type SpecName =
  | CpuSpec
  | MotherboardSpec
  | MemorySpec
  | GraphicsCardSpec
  | StorageSpec
  | PowerSupplySpec
  | CaseSpec
  | CoolerSpec

export type Outcome = 'compatible' | 'warning' | 'unknown' | 'incompatible'

export type Verdict = {
  outcome: Outcome
  values: Record<string, string | null>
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
      rule: 'memory_type'
      reason: 'memory_type_match' | 'memory_type_mismatch' | 'memory_type_unknown'
    }
  | {
      rule: 'memory_fit'
      reason:
        | 'memory_fits'
        | 'too_many_modules'
        | 'too_much_memory'
        | 'too_many_modules_and_too_much_memory'
        | 'memory_fit_unknown'
    }
  | {
      rule: 'storage_slots'
      reason:
        | 'storage_fits'
        | 'not_enough_m2_slots'
        | 'not_enough_sata_ports'
        | 'not_enough_m2_slots_or_sata_ports'
        | 'm2_sata_support_unknown'
        | 'storage_slots_unknown'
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
  | {
      rule: 'graphics_card_length'
      reason:
        | 'graphics_card_fits'
        | 'graphics_card_fits_tightly'
        | 'graphics_card_too_long'
        | 'graphics_card_length_unknown'
    }
  | {
      rule: 'power_supply_wattage'
      reason:
        | 'enough_power'
        | 'little_power_to_spare'
        | 'not_enough_power'
        | 'power_need_unknown'
    }
)

/** Something the Build seems to lack. It does not change the Outcome. */
export type Reminder =
  | 'no_cooler'
  | 'cooler_may_be_needed'
  | 'no_display_output'
  | 'graphics_card_may_be_needed'

export type Compatibility = { outcome: Outcome; verdicts: Verdict[] }

/** One Retailer's price and stock, as they were at `checked_at`. */
export type Offer = {
  retailer: string
  /** In EGP, such as "3999.00". Null when an out-of-stock Listing shows no real price. */
  price_egp: string | null
  /** True when the price may be outdated. It still counts. */
  price_is_old: boolean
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
  | { category: 'memory'; specs: Specs<MemorySpec> }
  | {
      category: 'graphics_card'
      specs: Specs<Exclude<GraphicsCardSpec, 'chipset'>> & { chipset: string | null }
    }
  | { category: 'storage'; specs: Specs<StorageSpec> }
  | { category: 'power_supply'; specs: Specs<PowerSupplySpec> }
  | { category: 'case'; specs: Specs<CaseSpec> }
  | {
      category: 'cooler'
      /** An air cooler has a height, and a liquid cooler a radiator. */
      specs: Specs<Exclude<CoolerSpec, 'cooler_type'>> & { cooler_type: 'air' | 'liquid' | null }
    }
)

export type Category = Product['category']

/** Something for each part of a Build. Storage drives are in the order they were added. */
export type PerPart<Value> = Record<Exclude<Category, 'storage'>, Value | null> & {
  storage: (Value | null)[]
}

/** What a Build costs, without delivery. */
export type BuildPrice = {
  /** In EGP, such as "11999.00". Null when no part has a price. */
  total_egp: string | null
  /** The one counted for each part: its cheapest in stock. Null when there is none. */
  offers: PerPart<Offer>
  some_parts_unpriced: boolean
}

export type Build = {
  /** Null when none is chosen or it no longer exists. */
  parts: PerPart<Product>
  compatibility: Compatibility | null
  reminders: Reminder[]
  /** Categories still to choose from, without what the CPU makes optional. */
  missing: Category[]
  price: BuildPrice
}

type Result<Data> =
  | { status: 'loading' }
  | { status: 'loaded'; data: Data }
  | { status: 'not_found' }
  | { status: 'failed' }

/** How long a sleeping server may take to wake up, and how long to leave it between tries. */
const WAKING_MS = 120_000
const RETRY_MS = 3_000

/** Whether the host answered in place of the server, which it does while that is waking up. */
const isWaking = (response: Response) =>
  [502, 503, 504].includes(response.status) ||
  (response.ok && !response.headers.get('Content-Type')?.includes('application/json'))

/** Like fetch, but waits for a server that is waking up. */
async function fetchAwake(path: string, options: RequestInit): Promise<Response> {
  const deadline = Date.now() + WAKING_MS
  let response = await fetch(path, options)
  while (isWaking(response) && Date.now() < deadline && !options.signal?.aborted) {
    await new Promise((resolve) => setTimeout(resolve, RETRY_MS))
    response = await fetch(path, options)
  }
  return response
}

async function load<Data>(path: string, signal: AbortSignal): Promise<Result<Data>> {
  try {
    const response = await fetchAwake(path, { signal })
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

/** Names each chosen Product, repeating a category that has several. */
const asQuery = (chosen: Chosen) =>
  CATEGORIES.flatMap((category) => idsIn(chosen, category).map((id) => [category, String(id)]))

function withQuery(path: string, parameters: string[][]) {
  const query = new URLSearchParams(parameters)
  return query.size ? `${path}?${query}` : path
}

export function useProducts(category: Category, chosen: Chosen) {
  // The Build's own Product of this category would be replaced, so it plays no part. Storage
  // drives are added to those already there.
  const others = allowsSeveral(category) ? chosen : { ...chosen, [category]: undefined }
  return usePublicApi<Product[]>(
    withQuery('/api/products', [
      ['category', category],
      ...asQuery(others),
    ]),
  )
}

export const useBuild = (chosen: Chosen) =>
  usePublicApi<Build>(withQuery('/api/build', asQuery(chosen)))

/** A Build that someone shared, at current prices. */
export const useSharedBuild = (id: string) =>
  usePublicApi<Build>(`/api/shared-builds/${encodeURIComponent(id)}`)

/** Keeps the Build as it is now, and returns the id to open it with, or null if that failed. */
export async function shareBuild(chosen: Chosen): Promise<string | null> {
  try {
    const response = await fetchAwake('/api/shared-builds', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(chosen),
    })
    if (!response.ok) return null
    const shared: { id: string } = await response.json()
    return shared.id
  } catch {
    return null
  }
}

export const useProduct = (id: string) =>
  usePublicApi<Product>(`/api/products/${encodeURIComponent(id)}`)
