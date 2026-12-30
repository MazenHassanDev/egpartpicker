import { useEffect, useState } from 'react'

/** A null spec is not known. */
type Specs<Name extends string> = Record<Name, string | number | boolean | null>

export type CpuSpec =
  | 'socket'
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

export type SpecName = CpuSpec | MotherboardSpec

export type Product = {
  id: number
  manufacturer: string
  name: string
  part_number: string
} & (
  | { category: 'cpu'; specs: Specs<CpuSpec> }
  | { category: 'motherboard'; specs: Specs<MotherboardSpec> }
)

export type Category = Product['category']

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

export const useProducts = (category: Category) =>
  usePublicApi<Product[]>(`/api/products?category=${category}`)

export const useProduct = (id: string) =>
  usePublicApi<Product>(`/api/products/${encodeURIComponent(id)}`)
