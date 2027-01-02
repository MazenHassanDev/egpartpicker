import { render } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'
import { App } from '../App'
import '../i18n'

/**
 * Stands in for the public API. Anything not listed is answered with a 404. What the website sends
 * is listed with its method and body, such as `POST /api/shared-builds {"cpu":1}`.
 */
export function publicApiReturns(responses: Record<string, unknown>) {
  vi.stubGlobal('fetch', async (url: string, { method, body }: RequestInit = {}) => {
    const request = method ? `${method} ${url} ${body}` : url
    return request in responses
      ? Response.json(responses[request])
      : new Response('Not Found', { status: 404 })
  })
}

export function publicApiIsDown() {
  vi.stubGlobal('fetch', async () => new Response('Server Error', { status: 500 }))
}

/** Stands in for a server that is waking up: its host answers for it a few times. */
export function publicApiWakesUpAfter(answers: Response[], responses: Record<string, unknown>) {
  const waiting = [...answers]
  vi.stubGlobal(
    'fetch',
    async (url: string) => waiting.shift() ?? Response.json(responses[url]),
  )
}

export function visit(address: string) {
  return render(
    <MemoryRouter initialEntries={[address]}>
      <App />
    </MemoryRouter>,
  )
}

export const ryzen = {
  id: 1,
  category: 'cpu',
  manufacturer: 'AMD',
  name: 'Ryzen 5 7600',
  part_number: '100-100001015BOX',
  offers: [],
  specs: {
    socket: 'AM5',
    generation: 'Ryzen 7000',
    cores: 6,
    threads: 12,
    base_clock_mhz: 3800,
    boost_clock_mhz: 5100,
    tdp_watts: 65,
    integrated_graphics: true,
    cooler_included: false,
  },
}

export const b650 = {
  id: 2,
  category: 'motherboard',
  manufacturer: 'MSI',
  name: 'PRO B650M-A WIFI',
  part_number: '7D77-001R',
  offers: [],
  specs: {
    socket: 'AM5',
    motherboard_chipset: 'B650',
    form_factor: 'Micro-ATX',
    memory_type: 'DDR5',
    memory_slots: 4,
    max_memory_gb: null,
    m2_slots: 2,
    sata_ports: 0,
  },
}

export const fury = {
  id: 5,
  category: 'memory',
  manufacturer: 'Kingston',
  name: 'FURY Beast 32GB',
  part_number: 'KF560C30BBK2-32',
  offers: [],
  specs: { memory_type: 'DDR5', modules: 2, capacity_gb: 32, speed_mts: 6000, cas_latency: 30 },
}

export const ssd = {
  id: 6,
  category: 'storage',
  manufacturer: 'Samsung',
  name: '990 PRO 2TB',
  part_number: 'MZ-V9P2T0BW',
  offers: [],
  specs: { storage_type: 'SSD', connection: 'M.2', capacity_gb: 2000 },
}

export const lancool = {
  id: 8,
  category: 'case',
  manufacturer: 'Lian Li',
  name: 'LANCOOL 216',
  part_number: 'G99.LAN216X.00',
  offers: [],
  specs: {
    largest_motherboard: 'E-ATX',
    max_graphics_card_mm: 392,
    max_cooler_height_mm: 180,
    max_radiator_120_mm: 360,
    max_radiator_140_mm: 0,
  },
}

export const ak400 = {
  id: 9,
  category: 'cooler',
  manufacturer: 'DeepCool',
  name: 'AK400',
  part_number: 'R-AK400-BKNNMN-G-1',
  offers: [],
  specs: { cooler_type: 'air', sockets: ['AM4', 'AM5'], height_mm: 155, radiator_mm: null },
}

export const windforce = {
  id: 10,
  category: 'graphics_card',
  manufacturer: 'Gigabyte',
  name: 'RTX 5070 WINDFORCE',
  part_number: 'GV-N5070WF3OC-12GD',
  offers: [],
  specs: { chipset: 'RTX 5070', memory_gb: 12, length_mm: 282, power_watts: 250 },
}

export const rm750e = {
  id: 11,
  category: 'power_supply',
  manufacturer: 'Corsair',
  name: 'RM750e',
  part_number: 'CP-9020295',
  offers: [],
  specs: { capacity_watts: 750 },
}
