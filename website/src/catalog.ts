import type {
  CaseSpec,
  Category,
  CoolerSpec,
  CpuSpec,
  GraphicsCardSpec,
  MemorySpec,
  MotherboardSpec,
  PowerSupplySpec,
  Product,
  SpecData,
  SpecName,
  StorageSpec,
} from './api'

/** Narrows a category's list to the Products whose spec equals, reaches or stays within a value. */
export type Filter<Spec extends SpecName = SpecName> = {
  spec: Spec
  keeps: 'equal' | 'at_least' | 'at_most' | 'at_least_size'
}

type CategorySpecs = {
  /** In display order. */
  specs: SpecName[]
  /** Those that also appear in the category's list. */
  summary: SpecName[]
  filters: Filter[]
}

/** Motherboard sizes, smallest first. A case that holds one also holds those before it. */
export const FORM_FACTORS = ['Mini-ITX', 'Micro-ATX', 'ATX', 'E-ATX']

export const CATALOG: Record<Category, CategorySpecs> = {
  cpu: {
    specs: [
      'socket',
      'generation',
      'cores',
      'threads',
      'base_clock_mhz',
      'boost_clock_mhz',
      'tdp_watts',
      'integrated_graphics',
      'cooler_included',
    ] satisfies CpuSpec[],
    summary: ['socket', 'cores', 'boost_clock_mhz'] satisfies CpuSpec[],
    filters: [
      { spec: 'socket', keeps: 'equal' },
      { spec: 'cores', keeps: 'at_least' },
      { spec: 'integrated_graphics', keeps: 'equal' },
    ] satisfies Filter<CpuSpec>[],
  },
  motherboard: {
    specs: [
      'socket',
      'motherboard_chipset',
      'form_factor',
      'memory_type',
      'memory_slots',
      'max_memory_gb',
      'm2_slots',
      'sata_ports',
    ] satisfies MotherboardSpec[],
    summary: ['socket', 'form_factor', 'memory_type'] satisfies MotherboardSpec[],
    filters: [
      { spec: 'socket', keeps: 'equal' },
      { spec: 'motherboard_chipset', keeps: 'equal' },
      { spec: 'form_factor', keeps: 'equal' },
      { spec: 'memory_type', keeps: 'equal' },
    ] satisfies Filter<MotherboardSpec>[],
  },
  memory: {
    specs: [
      'memory_type',
      'capacity_gb',
      'modules',
      'speed_mts',
      'cas_latency',
    ] satisfies MemorySpec[],
    summary: ['memory_type', 'capacity_gb', 'modules', 'speed_mts'] satisfies MemorySpec[],
    filters: [
      { spec: 'memory_type', keeps: 'equal' },
      { spec: 'capacity_gb', keeps: 'equal' },
      { spec: 'modules', keeps: 'equal' },
      { spec: 'speed_mts', keeps: 'at_least' },
    ] satisfies Filter<MemorySpec>[],
  },
  graphics_card: {
    specs: ['chipset', 'memory_gb', 'length_mm', 'power_watts'] satisfies GraphicsCardSpec[],
    summary: ['chipset', 'memory_gb', 'length_mm'] satisfies GraphicsCardSpec[],
    filters: [
      { spec: 'chipset', keeps: 'equal' },
      { spec: 'memory_gb', keeps: 'at_least' },
      { spec: 'length_mm', keeps: 'at_most' },
    ] satisfies Filter<GraphicsCardSpec>[],
  },
  storage: {
    specs: ['storage_type', 'connection', 'capacity_gb'] satisfies StorageSpec[],
    summary: ['storage_type', 'connection', 'capacity_gb'] satisfies StorageSpec[],
    filters: [
      { spec: 'storage_type', keeps: 'equal' },
      { spec: 'connection', keeps: 'equal' },
      { spec: 'capacity_gb', keeps: 'at_least' },
    ] satisfies Filter<StorageSpec>[],
  },
  power_supply: {
    specs: ['capacity_watts'] satisfies PowerSupplySpec[],
    summary: ['capacity_watts'] satisfies PowerSupplySpec[],
    filters: [
      { spec: 'capacity_watts', keeps: 'at_least' },
    ] satisfies Filter<PowerSupplySpec>[],
  },
  case: {
    specs: [
      'largest_motherboard',
      'max_graphics_card_mm',
      'max_cooler_height_mm',
      'max_radiator_120_mm',
      'max_radiator_140_mm',
    ] satisfies CaseSpec[],
    summary: ['largest_motherboard', 'max_graphics_card_mm', 'max_cooler_height_mm'] satisfies CaseSpec[],
    filters: [
      { spec: 'largest_motherboard', keeps: 'at_least_size' },
      { spec: 'max_graphics_card_mm', keeps: 'at_least' },
      { spec: 'max_cooler_height_mm', keeps: 'at_least' },
    ] satisfies Filter<CaseSpec>[],
  },
  cooler: {
    specs: ['cooler_type', 'sockets', 'height_mm', 'radiator_mm'] satisfies CoolerSpec[],
    summary: ['cooler_type', 'height_mm', 'radiator_mm'] satisfies CoolerSpec[],
    filters: [
      { spec: 'cooler_type', keeps: 'equal' },
      { spec: 'sockets', keeps: 'equal' },
      { spec: 'height_mm', keeps: 'at_most' },
      { spec: 'radiator_mm', keeps: 'equal' },
    ] satisfies Filter<CoolerSpec>[],
  },
}

export const CATEGORIES = Object.keys(CATALOG) as Category[]

/** Whether a Build can hold more than one Product of the category. */
export const allowsSeveral = (category: Category): category is 'storage' => category === 'storage'

export const isCategory = (value: string | undefined): value is Category =>
  CATEGORIES.some((category) => category === value)

/** Null when it is not known, or does not apply. */
export function specOf(product: Product, name: SpecName): SpecData {
  const specs: Partial<Record<SpecName, SpecData>> = product.specs
  return specs[name] ?? null
}

/** Whether this type of cooler has no such size, which is not the same as nobody knowing it. */
export function doesNotApply(product: Product, name: SpecName) {
  if (product.category !== 'cooler') return false
  const type = product.specs.cooler_type
  return (name === 'height_mm' && type === 'liquid') || (name === 'radiator_mm' && type === 'air')
}

/** Whether nobody has confirmed a spec that the Product should have. */
export const isNotKnown = (product: Product, name: SpecName) =>
  specOf(product, name) === null && !doesNotApply(product, name)

export const fullName = (product: Product) => `${product.manufacturer} ${product.name}`

/** Where the graphics cards that share a Chipset are listed. */
export const chipsetAddress = (chipset: string) =>
  `/categories/graphics_card?${new URLSearchParams({ chipset })}`
