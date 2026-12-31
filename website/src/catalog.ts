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
  SpecName,
  StorageSpec,
} from './api'

/** The specs of each category in display order. `summary` specs also appear in the category's list. */
export const CATALOG: Record<Category, { specs: SpecName[]; summary: SpecName[] }> = {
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
  },
  graphics_card: {
    specs: ['chipset', 'memory_gb', 'length_mm', 'power_watts'] satisfies GraphicsCardSpec[],
    summary: ['chipset', 'memory_gb', 'length_mm'] satisfies GraphicsCardSpec[],
  },
  storage: {
    specs: ['storage_type', 'connection', 'capacity_gb'] satisfies StorageSpec[],
    summary: ['storage_type', 'connection', 'capacity_gb'] satisfies StorageSpec[],
  },
  power_supply: {
    specs: ['capacity_watts'] satisfies PowerSupplySpec[],
    summary: ['capacity_watts'] satisfies PowerSupplySpec[],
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
  },
  cooler: {
    specs: ['cooler_type', 'sockets', 'height_mm', 'radiator_mm'] satisfies CoolerSpec[],
    summary: ['cooler_type', 'height_mm', 'radiator_mm'] satisfies CoolerSpec[],
  },
}

export const CATEGORIES = Object.keys(CATALOG) as Category[]

/** Whether a Build can hold more than one Product of the category. */
export const allowsSeveral = (category: Category): category is 'storage' => category === 'storage'

export const isCategory = (value: string | undefined): value is Category =>
  CATEGORIES.some((category) => category === value)

export const fullName = (product: Product) => `${product.manufacturer} ${product.name}`

/** Where the graphics cards that share a Chipset are listed. */
export const chipsetAddress = (chipset: string) =>
  `/categories/graphics_card?${new URLSearchParams({ chipset })}`
