import { act, cleanup, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, test, vi } from 'vitest'
import type { BuildPrice } from './api'
import { ak400, b650, lancool, publicApiIsDown, publicApiReturns, ryzen, visit } from './test/website'

const b450 = { ...b650, id: 3, name: 'B450 TOMAHAWK', part_number: '7C02-020R' }
const ryzen9700 = { ...ryzen, id: 4, name: 'Ryzen 7 9700X', part_number: '100-100001404WOF' }

const verdict = (rule: string, outcome: string, reason: string, values = {}) => ({
  rule,
  outcome,
  reason,
  values,
})
const sockets = { cpu_socket: 'AM5', motherboard_socket: 'AM5' }
const works = {
  outcome: 'compatible',
  verdicts: [
    verdict('cpu_socket', 'compatible', 'socket_match', sockets),
    verdict('bios_support', 'compatible', 'bios_any_version'),
  ],
}
const wrongSocket = {
  outcome: 'incompatible',
  verdicts: [
    verdict('cpu_socket', 'incompatible', 'socket_mismatch', {
      cpu_socket: 'AM5',
      motherboard_socket: 'AM4',
    }),
    verdict('bios_support', 'unknown', 'bios_support_unknown'),
  ],
}
const needsUpdate = {
  outcome: 'warning',
  verdicts: [
    verdict('cpu_socket', 'compatible', 'socket_match', sockets),
    verdict('bios_support', 'warning', 'bios_version_needed', { minimum_version: '7D77v1D' }),
  ],
}

/** Marked so that right-to-left text does not reorder it. */
const isolated = (value: string) => `\u2068${value}\u2069`

const nothingPriced: BuildPrice = {
  total_egp: null,
  offers: { cpu: null, motherboard: null, case: null, cooler: null },
  some_parts_unpriced: false,
}

const build = (
  cpu: unknown,
  motherboard: unknown,
  compatibility: unknown = null,
  price: BuildPrice = nothingPriced,
) => ({
  parts: { cpu, motherboard, case: null, cooler: null },
  compatibility,
  reminders: [] as string[],
  price,
})

const responses = {
  '/api/build': build(null, null),
  '/api/build?cpu=1': build(ryzen, null),
  '/api/build?cpu=4': build(ryzen9700, null),
  '/api/build?motherboard=2': build(null, b650),
  '/api/build?cpu=1&motherboard=2': build(ryzen, b650, works),
  '/api/build?cpu=1&motherboard=3': build(ryzen, b450, wrongSocket),
  '/api/build?cpu=4&motherboard=2': build(ryzen9700, b650, needsUpdate),
  '/api/products?category=cpu': [ryzen, ryzen9700],
  '/api/products?category=cpu&cpu=1': [ryzen, ryzen9700],
  '/api/products?category=cpu&motherboard=2': [
    { ...ryzen, compatibility: works },
    { ...ryzen9700, compatibility: needsUpdate },
  ],
  '/api/products?category=motherboard': [b450, b650],
  '/api/products?category=motherboard&cpu=1': [
    { ...b450, compatibility: wrongSocket },
    { ...b650, compatibility: works },
  ],
  '/api/products/1': ryzen,
}

const part = async (category: string) => within(await screen.findByRole('region', { name: category }))
const click = async (role: 'link' | 'button' | 'checkbox', name: string) =>
  userEvent.click(await screen.findByRole(role, { name }))

describe('putting a Build together', () => {
  test('a visitor picks a CPU, then a motherboard, and sees that they work together', async () => {
    publicApiReturns(responses)
    visit('/')

    await click('link', 'Start a Build')
    await click('link', 'Choose a CPU')
    await click('button', 'Add to Build: AMD Ryzen 5 7600')
    await click('link', 'Choose a motherboard')
    await click('button', 'Add to Build: MSI PRO B650M-A WIFI')

    expect((await part('CPU')).getByRole('link', { name: 'AMD Ryzen 5 7600' })).toBeVisible()
    expect(
      (await part('Motherboard')).getByRole('link', { name: 'MSI PRO B650M-A WIFI' }),
    ).toBeVisible()
    expect((await part('CPU')).getByText('100-100001015BOX')).toBeVisible()
    const compatibility = await part('Compatibility')
    expect(compatibility.getByRole('status')).toHaveTextContent('Compatible')
    expect(compatibility.getByText(`The CPU and motherboard both use socket ${isolated('AM5')}.`)).toBeVisible()
  })

  test('the motherboard can be picked first', async () => {
    publicApiReturns(responses)
    visit('/categories/motherboard')

    await click('button', 'Add to Build: MSI PRO B650M-A WIFI')
    await click('link', 'Choose a CPU')
    await click('button', 'Add to Build: AMD Ryzen 7 9700X')

    const compatibility = await part('Compatibility')
    expect(compatibility.getByRole('status')).toHaveTextContent('Warning')
    expect(compatibility.getByText(/needs BIOS version \u20687D77v1D\u2069 or newer/)).toBeVisible()
  })

  test('a part can be replaced', async () => {
    publicApiReturns(responses)
    visit('/categories/cpu')
    await click('button', 'Add to Build: AMD Ryzen 5 7600')

    await click('link', 'Replace the CPU')
    await click('button', 'Replace in Build: AMD Ryzen 7 9700X')

    const cpu = await part('CPU')
    expect(cpu.getByRole('link', { name: 'AMD Ryzen 7 9700X' })).toBeVisible()
    expect(cpu.queryByRole('link', { name: 'AMD Ryzen 5 7600' })).not.toBeInTheDocument()
  })

  test('a part can be removed', async () => {
    publicApiReturns(responses)
    visit('/categories/cpu')
    await click('button', 'Add to Build: AMD Ryzen 5 7600')

    await click('button', 'Remove from Build: AMD Ryzen 5 7600')

    expect(await screen.findByRole('link', { name: 'Choose a CPU' })).toBeVisible()
  })

  test('a Product can be added from its own page', async () => {
    publicApiReturns(responses)
    visit('/products/1')

    await click('button', 'Add to Build: AMD Ryzen 5 7600')

    expect((await part('CPU')).getByRole('link', { name: 'AMD Ryzen 5 7600' })).toBeVisible()
  })

  test('the Build is still there on the next visit', async () => {
    publicApiReturns(responses)
    visit('/categories/cpu')
    await click('button', 'Add to Build: AMD Ryzen 5 7600')
    await part('CPU')
    cleanup()

    visit('/build')

    expect((await part('CPU')).getByRole('link', { name: 'AMD Ryzen 5 7600' })).toBeVisible()
  })

  test('a part added in another tab appears in this one', async () => {
    publicApiReturns(responses)
    visit('/categories/cpu')
    await click('button', 'Add to Build: AMD Ryzen 5 7600')
    await part('CPU')

    act(() => {
      const [key] = Object.keys(localStorage)
      localStorage.setItem(key, JSON.stringify({ cpu: 1, motherboard: 2 }))
      window.dispatchEvent(new StorageEvent('storage', { key }))
    })

    expect(await screen.findByRole('link', { name: 'MSI PRO B650M-A WIFI' })).toBeVisible()
  })
})

test('a Build still works when the browser refuses to store it', async () => {
  const refusal = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
    throw new DOMException('Full', 'QuotaExceededError')
  })
  publicApiReturns(responses)
  visit('/categories/cpu')

  await click('button', 'Add to Build: AMD Ryzen 5 7600')
  expect((await part('CPU')).getByRole('link', { name: 'AMD Ryzen 5 7600' })).toBeVisible()

  refusal.mockRestore()
  await click('button', 'Remove from Build: AMD Ryzen 5 7600')
  expect(await screen.findByRole('link', { name: 'Choose a CPU' })).toBeVisible()
})

describe('an incomplete Build', () => {
  test('is not presented as Compatible', async () => {
    publicApiReturns(responses)
    visit('/categories/cpu')

    await click('button', 'Add to Build: AMD Ryzen 5 7600')

    const compatibility = await part('Compatibility')
    expect(compatibility.getByText(/Add a CPU and a motherboard/)).toBeVisible()
    expect(compatibility.queryByText('Compatible')).not.toBeInTheDocument()
  })

  test('says when a chosen Product no longer exists, and lets the visitor remove it', async () => {
    publicApiReturns({ ...responses, '/api/build?cpu=1': build(null, null) })
    visit('/categories/cpu')
    await click('button', 'Add to Build: AMD Ryzen 5 7600')

    expect(await screen.findByText('The Product you chose is no longer listed.')).toBeVisible()
    await click('button', 'Remove from Build: CPU')

    expect(await screen.findByRole('link', { name: 'Choose a CPU' })).toBeVisible()
  })

  test('that cannot be loaded says so', async () => {
    publicApiIsDown()
    visit('/build')

    expect(await screen.findByRole('alert')).toHaveTextContent('could not be loaded')
  })
})

describe('Incompatible Products', () => {
  async function chooseMotherboardForRyzen() {
    publicApiReturns(responses)
    visit('/categories/cpu')
    await click('button', 'Add to Build: AMD Ryzen 5 7600')
    await click('link', 'Choose a motherboard')
    await screen.findByRole('link', { name: 'MSI PRO B650M-A WIFI' })
  }

  test('are hidden until the visitor reveals them with the reason', async () => {
    await chooseMotherboardForRyzen()
    expect(screen.queryByRole('link', { name: 'MSI B450 TOMAHAWK' })).not.toBeInTheDocument()

    await click('checkbox', 'Show Incompatible Products (1)')

    const row = within(screen.getByRole('row', { name: /B450 TOMAHAWK/ }))
    expect(row.getByText('Incompatible')).toBeVisible()
    expect(row.getByText(`The CPU uses socket ${isolated('AM5')}, but the motherboard uses ${isolated('AM4')}.`)).toBeVisible()
  })

  test('can still be added', async () => {
    await chooseMotherboardForRyzen()

    await click('checkbox', 'Show Incompatible Products (1)')
    await click('button', 'Add to Build: MSI B450 TOMAHAWK')

    const compatibility = await part('Compatibility')
    expect(compatibility.getByRole('status')).toHaveTextContent('Incompatible')
    expect(compatibility.getByText(/BIOS supports this CPU is not known/)).toBeVisible()
  })

  test('are not mistaken for an empty category when every Product is hidden', async () => {
    publicApiReturns({
      ...responses,
      '/api/products?category=motherboard&cpu=1': [{ ...b450, compatibility: wrongSocket }],
    })
    visit('/categories/cpu')
    await click('button', 'Add to Build: AMD Ryzen 5 7600')
    await click('link', 'Choose a motherboard')

    expect(await screen.findByText('Nothing here works with your Build.')).toBeVisible()
    expect(screen.queryByText('No Products here yet.')).not.toBeInTheDocument()
  })
})

test('a Product that needs a BIOS update is listed with the reason', async () => {
  publicApiReturns(responses)
  visit('/categories/motherboard')
  await click('button', 'Add to Build: MSI PRO B650M-A WIFI')
  await click('link', 'Choose a CPU')

  const row = within(await screen.findByRole('row', { name: /9700X/ }))
  expect(row.getByText('Warning')).toBeVisible()
  expect(row.getByText(/needs BIOS version \u20687D77v1D\u2069 or newer/)).toBeVisible()
})

test('an Unknown does not hide a Warning in the list', async () => {
  const compatibility = {
    outcome: 'unknown',
    verdicts: [verdict('cpu_socket', 'unknown', 'socket_unknown'), needsUpdate.verdicts[1]],
  }
  publicApiReturns({
    ...responses,
    '/api/products?category=cpu&motherboard=2': [{ ...ryzen9700, compatibility }],
  })
  visit('/categories/motherboard')
  await click('button', 'Add to Build: MSI PRO B650M-A WIFI')
  await click('link', 'Choose a CPU')

  const row = within(await screen.findByRole('row', { name: /9700X/ }))
  expect(row.getByText('Unknown')).toBeVisible()
  expect(row.getByText(/The socket of the CPU/)).toBeVisible()
  expect(row.getByText(/needs BIOS version/)).toBeVisible()
})

describe('the total price', () => {
  const offer = (retailer: string, price_egp: string, checked_at: string) => ({
    retailer,
    price_egp,
    available: true,
    in_stock: true,
    checked_at,
    url: 'https://example.com/',
  })
  const cpuOffer = offer('El Badr', '8000.00', '2026-12-30T10:00:00Z')
  const cheaperCpuOffer = offer('El Badr', '7500.50', '2026-12-30T10:00:00Z')
  const boardOffer = offer('Another', '3999.00', '2026-12-28T10:00:00Z')
  const price = (
    total_egp: string | null,
    cpu: BuildPrice['offers']['cpu'],
    motherboard: BuildPrice['offers']['motherboard'],
    some_parts_unpriced = false,
  ): BuildPrice => ({
    total_egp,
    offers: { ...nothingPriced.offers, cpu, motherboard },
    some_parts_unpriced,
  })

  const priced = {
    ...responses,
    '/api/build?cpu=1': build(ryzen, null, null, price('8000.00', cpuOffer, null)),
    '/api/build?cpu=1&motherboard=2': build(
      ryzen,
      b650,
      works,
      price('11999.00', cpuOffer, boardOffer),
    ),
    '/api/build?cpu=4&motherboard=2': build(
      ryzen9700,
      b650,
      works,
      price('11499.50', cheaperCpuOffer, boardOffer),
    ),
    '/api/build?motherboard=2': build(null, b650, null, price('3999.00', null, boardOffer)),
  }

  test('follows each part that is added, replaced or removed', async () => {
    publicApiReturns(priced)
    visit('/categories/cpu')

    await click('button', 'Add to Build: AMD Ryzen 5 7600')
    expect((await part('Total price')).getByText(/^EGP\s8,000$/)).toBeVisible()

    await click('link', 'Choose a motherboard')
    await click('button', 'Add to Build: MSI PRO B650M-A WIFI')
    expect((await part('Total price')).getByText(/^EGP\s11,999$/)).toBeVisible()

    await click('link', 'Replace the CPU')
    await click('button', 'Replace in Build: AMD Ryzen 7 9700X')
    expect((await part('Total price')).getByText(/^EGP\s11,499\.50$/)).toBeVisible()

    await click('button', 'Remove from Build: AMD Ryzen 7 9700X')
    expect(await screen.findByRole('link', { name: 'Choose a CPU' })).toBeVisible()
    expect((await part('Total price')).getByText(/^EGP\s3,999$/)).toBeVisible()
  })

  test('comes with the Retailer and time of each price, and leaves out delivery', async () => {
    localStorage.setItem('build', JSON.stringify({ cpu: 1, motherboard: 2 }))
    publicApiReturns(priced)
    visit('/build')

    const cpu = await part('CPU')
    expect(cpu.getByText(/^EGP\s8,000$/)).toBeVisible()
    expect(cpu.getByText('El Badr')).toBeVisible()
    expect(cpu.getByText(/Dec 30, 2026/)).toHaveAttribute('datetime', '2026-12-30T10:00:00Z')
    expect(cpu.getByText(/^Last checked:/)).toHaveTextContent(/Dec 30, 2026/)
    const motherboard = await part('Motherboard')
    expect(motherboard.getByText('Another')).toBeVisible()
    expect(motherboard.getByText(/Dec 28, 2026/)).toBeVisible()
    const total = await part('Total price')
    expect(total.getByText('Delivery is not included.')).toBeVisible()
    expect(total.queryByText(/Some parts have no price/)).not.toBeInTheDocument()
  })

  test('says when some parts have no price, and keeps them in the Build', async () => {
    localStorage.setItem('build', JSON.stringify({ cpu: 1, motherboard: 2 }))
    publicApiReturns({
      ...priced,
      '/api/build?cpu=1&motherboard=2': build(
        { ...ryzen, offers: [{ ...cpuOffer, in_stock: false }] },
        b650,
        works,
        price('3999.00', null, boardOffer, true),
      ),
    })
    visit('/build')

    const cpu = await part('CPU')
    expect(cpu.getByRole('link', { name: 'AMD Ryzen 5 7600' })).toBeVisible()
    expect(cpu.getByText('Not in stock at any Retailer we track.')).toBeVisible()
    const total = await part('Total price')
    expect(total.getByText(/^EGP\s3,999$/)).toBeVisible()
    expect(total.getByText('Some parts have no price and are not counted.')).toBeVisible()
  })

  test('does not call a part out of stock when nobody has checked', async () => {
    localStorage.setItem('build', JSON.stringify({ cpu: 1 }))
    publicApiReturns({
      ...priced,
      '/api/build?cpu=1': build(ryzen, null, null, price(null, null, null, true)),
    })
    visit('/build')

    const cpu = await part('CPU')
    expect(cpu.getByText('We have no prices for this Product yet.')).toBeVisible()
    expect(cpu.queryByText(/Not in stock/)).not.toBeInTheDocument()
  })

  test('is not shown as zero when no part has a price', async () => {
    localStorage.setItem('build', JSON.stringify({ cpu: 1 }))
    publicApiReturns({
      ...priced,
      '/api/build?cpu=1': build(ryzen, null, null, price(null, null, null, true)),
    })
    visit('/build')

    const total = await part('Total price')
    expect(total.getByText('None of your parts has a price.')).toBeVisible()
    expect(total.queryByText(/EGP/)).not.toBeInTheDocument()
  })

  test('waits for a first part', async () => {
    publicApiReturns(priced)
    visit('/build')

    const total = await part('Total price')
    expect(total.getByText('Add a part to see what your Build costs.')).toBeVisible()
  })
})

describe('cases and coolers', () => {
  const withCooler = {
    ...build(ryzen, null),
    parts: { cpu: ryzen, motherboard: null, case: null, cooler: ak400 },
  }
  const complete = {
    ...build(ryzen, null, {
      outcome: 'incompatible',
      verdicts: [
        verdict('cooler_socket', 'compatible', 'cooler_supports_socket', { cpu_socket: 'AM5' }),
        verdict('cooler_size', 'incompatible', 'cooler_too_tall', {
          height_mm: 155,
          max_cooler_height_mm: 150,
        }),
      ],
    }),
    parts: { cpu: ryzen, motherboard: null, case: lancool, cooler: ak400 },
  }

  test('can be added, and are judged with the relevant numbers', async () => {
    localStorage.setItem('build', JSON.stringify({ cpu: 1 }))
    publicApiReturns({
      ...responses,
      '/api/products?category=cooler&cpu=1': [ak400],
      '/api/build?cpu=1&cooler=6': withCooler,
      '/api/products?category=case&cpu=1&cooler=6': [lancool],
      '/api/build?cpu=1&case=5&cooler=6': complete,
    })
    visit('/build')

    await click('link', 'Choose a cooler')
    await click('button', 'Add to Build: DeepCool AK400')
    await click('link', 'Choose a case')
    await click('button', 'Add to Build: Lian Li LANCOOL 216')

    expect((await part('Case')).getByRole('link', { name: 'Lian Li LANCOOL 216' })).toBeVisible()
    expect((await part('Cooler')).getByRole('link', { name: 'DeepCool AK400' })).toBeVisible()
    const compatibility = await part('Compatibility')
    expect(compatibility.getByText('Cooler size')).toBeVisible()
    expect(
      compatibility.getByText(
        `The cooler is ${isolated('155')} mm tall, but the case has room for ${isolated('150')} mm.`,
      ),
    ).toBeVisible()
  })

  test.each([
    ['no_cooler', 'This CPU comes without a cooler. Remember to add one.'],
    [
      'cooler_may_be_missing',
      'Whether this CPU comes with a cooler is not known. You may need to add one.',
    ],
  ])('a Build with the reminder %s says so without changing its Outcome', async (code, text) => {
    localStorage.setItem('build', JSON.stringify({ cpu: 1, motherboard: 2 }))
    publicApiReturns({
      ...responses,
      '/api/build?cpu=1&motherboard=2': { ...build(ryzen, b650, works), reminders: [code] },
    })
    visit('/build')

    expect((await part('Reminders')).getByText(text)).toBeVisible()
    expect((await part('Compatibility')).getByRole('status')).toHaveTextContent('Compatible')
  })

  test('there are no Reminders when nothing is missing', async () => {
    publicApiReturns(responses)
    visit('/build')

    await part('Compatibility')
    expect(screen.queryByRole('region', { name: 'Reminders' })).not.toBeInTheDocument()
  })
})
