import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { BrowserRouter } from 'react-router'
import { afterEach, describe, expect, test } from 'vitest'
import { App } from './App'
import {
  ak400,
  b650,
  fury,
  lancool,
  publicApiReturns,
  rm750e,
  ryzen,
  ssd,
  windforce,
} from './test/website'

const ryzen9700 = { ...ryzen, id: 4, name: 'Ryzen 7 9700X', part_number: '100-100001404WOF' }

/** Opens the website with a real address bar, so that it can be refreshed. */
function open(address: string) {
  window.history.replaceState(null, '', address)
  refresh()
}

function refresh() {
  cleanup()
  render(
    <BrowserRouter useTransitions={false}>
      <App />
    </BrowserRouter>,
  )
}

afterEach(() => window.history.replaceState(null, '', '/'))

/** The listed Products, from top to bottom. */
async function listed() {
  await screen.findByRole('searchbox')
  return screen.queryAllByRole('rowheader').map((product) => product.textContent)
}

const search = async (text: string) => userEvent.type(await screen.findByRole('searchbox'), text)

describe('searching a category', () => {
  test('finds Products by any words of their name, in any order and case', async () => {
    publicApiReturns({ '/api/products?category=cpu': [ryzen, ryzen9700] })
    open('/categories/cpu')

    await search('9700x amd')

    expect(await listed()).toEqual(['AMD Ryzen 7 9700X'])
  })

  test('does not depend on spaces', async () => {
    publicApiReturns({ '/api/products?category=graphics_card': [windforce] })
    open('/categories/graphics_card')

    await search('rtx5070')

    expect(await listed()).toEqual(['Gigabyte RTX 5070 WINDFORCE'])
  })

  test('says when nothing matches, unlike an empty category', async () => {
    publicApiReturns({ '/api/products?category=cpu': [ryzen] })
    open('/categories/cpu')

    await search('threadripper')

    expect(await screen.findByText('No Products match your search and filters.')).toBeVisible()
    expect(screen.queryByText('No Products here yet.')).not.toBeInTheDocument()
  })

  test('is still there after a refresh', async () => {
    publicApiReturns({ '/api/products?category=cpu': [ryzen, ryzen9700] })
    open('/categories/cpu')
    await search('9700X')

    refresh()

    expect(await listed()).toEqual(['AMD Ryzen 7 9700X'])
    expect(screen.getByRole('searchbox')).toHaveValue('9700X')
  })
})

/** Without the characters that keep "750 W" in order on a right-to-left page. */
const plain = (text: string | null) => text?.replace(/[\u2068\u2069]/g, '')

async function choose(filter: string, option: string) {
  const choices = await screen.findByRole('combobox', { name: filter })
  await userEvent.selectOptions(
    choices,
    within(choices).getByRole('option', { name: (name) => plain(name) === option }),
  )
}

const chosen = (filter: string) =>
  plain(screen.getByRole<HTMLSelectElement>('combobox', { name: filter }).selectedOptions[0].text)

describe('filtering a category', () => {
  const am4 = {
    ...ryzen,
    id: 20,
    name: 'Ryzen 5 5600',
    specs: { ...ryzen.specs, socket: 'AM4', integrated_graphics: false },
  }
  const unconfirmed = {
    ...ryzen,
    id: 21,
    name: 'Ryzen X',
    specs: { ...ryzen.specs, socket: null, cores: null },
  }
  const twelveCores = {
    ...ryzen,
    id: 22,
    name: 'Ryzen 9 9900X',
    specs: { ...ryzen.specs, cores: 12 },
  }
  const cpus = { '/api/products?category=cpu': [am4, ryzen, unconfirmed, twelveCores] }

  test('keeps the Products with the chosen spec, and can be undone', async () => {
    publicApiReturns(cpus)
    open('/categories/cpu')

    await choose('Socket', 'AM4')
    expect(await listed()).toEqual(['AMD Ryzen 5 5600'])

    await choose('Socket', 'Any')
    expect(await listed()).toHaveLength(4)
  })

  test('by yes or no', async () => {
    publicApiReturns(cpus)
    open('/categories/cpu')

    await choose('Integrated graphics', 'No')

    expect(await listed()).toEqual(['AMD Ryzen 5 5600'])
  })

  test('by a minimum includes everything above it, but not what is not known', async () => {
    publicApiReturns(cpus)
    open('/categories/cpu')

    await choose('Cores', '6 or more')
    expect(await listed()).toEqual(['AMD Ryzen 5 5600', 'AMD Ryzen 5 7600', 'AMD Ryzen 9 9900X'])

    await choose('Cores', '12 or more')
    expect(await listed()).toEqual(['AMD Ryzen 9 9900X'])
  })

  test('can find the Products whose spec is not known', async () => {
    publicApiReturns(cpus)
    open('/categories/cpu')

    await choose('Socket', 'Not known')

    expect(await listed()).toEqual(['AMD Ryzen X'])
  })

  test('works together with other filters and the search, also after a refresh', async () => {
    publicApiReturns(cpus)
    open('/categories/cpu')
    await choose('Socket', 'AM5')
    await choose('Cores', '6 or more')
    await search('7600')

    refresh()

    expect(await listed()).toEqual(['AMD Ryzen 5 7600'])
    expect(chosen('Socket')).toBe('AM5')

    await userEvent.click(screen.getByRole('button', { name: 'Clear search and filters' }))
    expect(await listed()).toHaveLength(4)
    expect(screen.getByRole('searchbox')).toHaveValue('')
  })

  test('by a maximum keeps what is short enough, with units', async () => {
    const long = { ...windforce, id: 30, name: 'RTX 5070 GAMING', specs: { ...windforce.specs, length_mm: 338 } }
    publicApiReturns({ '/api/products?category=graphics_card': [windforce, long] })
    open('/categories/graphics_card')

    await choose('Length', '282 mm or less')

    expect(await listed()).toEqual(['Gigabyte RTX 5070 WINDFORCE'])
  })

  test('finds a cooler by any of its sockets, and does not call the height of a liquid one unknown', async () => {
    const liquid = {
      ...ak400,
      id: 31,
      name: 'LS520',
      specs: { cooler_type: 'liquid', sockets: ['AM5'], height_mm: null, radiator_mm: 240 },
    }
    publicApiReturns({ '/api/products?category=cooler': [ak400, liquid] })
    open('/categories/cooler')

    const heights = within(await screen.findByRole('combobox', { name: 'Height' }))
    expect(heights.queryByRole('option', { name: 'Not known' })).not.toBeInTheDocument()

    await choose('Supported sockets', 'AM5')
    expect(await listed()).toHaveLength(2)
    await choose('Supported sockets', 'AM4')
    expect(await listed()).toEqual(['DeepCool AK400'])
    await choose('Supported sockets', 'Any')
    await choose('Type', 'All-in-one liquid')
    expect(await listed()).toEqual(['DeepCool LS520'])
  })

  test('from an old address still shows what is filtered, and ignores nonsense', async () => {
    publicApiReturns(cpus)
    open('/categories/cpu?socket=AM3&cores=many')

    expect(await listed()).toEqual([])
    expect(chosen('Socket')).toBe('AM3')

    await choose('Socket', 'Any')
    expect(await listed()).toHaveLength(4)
  })

  test('is never applied without being shown', async () => {
    publicApiReturns(cpus)
    open('/categories/cpu?cores=12.0')

    expect(await listed()).toHaveLength(4)
    expect(chosen('Cores')).toBe('Any')
  })

  test('by motherboard size includes the cases that hold larger ones', async () => {
    const holding = (id: number, name: string, largest_motherboard: string | null) => ({
      ...lancool,
      id,
      name,
      specs: { ...lancool.specs, largest_motherboard },
    })
    publicApiReturns({
      '/api/products?category=case': [
        holding(60, 'Large', 'E-ATX'),
        holding(61, 'Medium', 'ATX'),
        holding(62, 'Not confirmed', null),
        holding(63, 'Small', 'Micro-ATX'),
        holding(64, 'Tiny', 'Mini-ITX'),
      ],
    })
    open('/categories/case')

    await choose('Largest motherboard', 'Micro-ATX or larger')

    expect(await listed()).toEqual(['Lian Li Large', 'Lian Li Medium', 'Lian Li Small'])
    const sizes = within(screen.getByRole('combobox', { name: 'Largest motherboard' }))
    expect(sizes.getAllByRole('option').map((option) => plain(option.textContent))).toEqual([
      'Any',
      'Mini-ITX or larger',
      'Micro-ATX or larger',
      'ATX or larger',
      'E-ATX or larger',
      'Not known',
    ])
  })

  test.each([
    ['cpu', ryzen],
    ['motherboard', b650],
    ['memory', fury],
    ['graphics_card', windforce],
    ['storage', ssd],
    ['power_supply', rm750e],
    ['case', lancool],
    ['cooler', ak400],
  ])('is possible for %s', async (category, product) => {
    publicApiReturns({ [`/api/products?category=${category}`]: [product] })
    open(`/categories/${category}`)

    await listed()

    // Besides the order.
    expect(screen.getAllByRole('combobox').length).toBeGreaterThan(1)
  })
})

describe('sorting by price', () => {
  const offer = (price_egp: string | null, in_stock = true) => ({
    retailer: 'El Badr',
    price_egp,
    price_is_old: false,
    available: true,
    in_stock,
    checked_at: '2026-12-30T10:00:00Z',
    url: `https://elbadrgroupeg.store/${price_egp}`,
  })
  const cpu = (id: number, name: string, offers: unknown[]) => ({ ...ryzen, id, name, offers })
  const cpus = [
    cpu(40, 'Never priced', []),
    cpu(41, 'Dear', [offer('12000.00'), offer('13000.00')]),
    cpu(42, 'Sold out', [offer('1000.00', false)]),
    cpu(43, 'Cheap', [offer('9000.00'), offer('500.00', false)]),
  ]

  test('goes by the cheapest in-stock price, with unpriced Products last', async () => {
    publicApiReturns({ '/api/products?category=cpu': cpus })
    open('/categories/cpu')
    expect((await listed())[0]).toBe('AMD Never priced')

    await choose('Sort by', 'Price, lowest first')

    const sorted = ['AMD Cheap', 'AMD Dear', 'AMD Never priced', 'AMD Sold out']
    expect(await listed()).toEqual(sorted)
    refresh()
    expect(await listed()).toEqual(sorted)
  })

  test('shows the price it goes by, and when it was checked', async () => {
    publicApiReturns({ '/api/products?category=cpu': cpus })
    open('/categories/cpu')

    const row = within(await screen.findByRole('row', { name: /Dear/ }))
    expect(row.getByText(/12,000/)).toBeVisible()
    expect(row.getByText('El Badr')).toBeVisible()
    expect(row.getByText(/Dec 30, 2026/)).toBeVisible()
    expect(
      within(screen.getByRole('row', { name: /Sold out/ })).getByText('Not in stock at any Retailer we track.'),
    ).toBeVisible()
  })
})

test('an old price in a list is labelled, and can still be the cheapest', async () => {
  const offer = {
    retailer: 'El Badr',
    price_egp: '9000.00',
    price_is_old: true,
    available: true,
    in_stock: true,
    checked_at: '2026-12-20T10:00:00Z',
    url: 'https://elbadrgroupeg.store/old',
  }
  const recent = { ...offer, price_egp: '9500.00', price_is_old: false, url: 'https://example.com/' }
  publicApiReturns({
    '/api/products?category=cpu': [
      { ...ryzen, id: 44, name: 'Old', offers: [offer, recent] },
      { ...ryzen, id: 45, name: 'Recent', offers: [recent] },
    ],
  })
  open('/categories/cpu')

  const old = within(await screen.findByRole('row', { name: /AMD Old/ }))
  expect(old.getByText(/9,000/)).toBeVisible()
  expect(old.getByText('May be outdated')).toBeVisible()
  expect(old.getByText(/Dec 20, 2026/)).toBeVisible()
  const other = within(screen.getByRole('row', { name: /AMD Recent/ }))
  expect(other.queryByText('May be outdated')).not.toBeInTheDocument()
})

describe('with a Build', () => {
  const judged = (product: object, outcome: string) => ({
    ...product,
    compatibility: { outcome, verdicts: [] },
  })
  const am4 = { ...b650, id: 50, name: 'B450 TOMAHAWK', specs: { ...b650.specs, socket: 'AM4' } }
  const boards = {
    '/api/products?category=motherboard&cpu=1': [judged(am4, 'incompatible'), judged(b650, 'compatible')],
  }

  test('Incompatible Products stay hidden, and only those that match are counted', async () => {
    localStorage.setItem('build', '{"cpu":1}')
    publicApiReturns(boards)
    open('/categories/motherboard')

    await choose('Socket', 'AM4')
    expect(await listed()).toEqual([])
    expect(
      screen.getByText('Every Product that matches your search and filters is Incompatible with your Build.'),
    ).toBeVisible()
    await userEvent.click(screen.getByRole('checkbox', { name: 'Show Incompatible Products (1)' }))
    expect(await listed()).toEqual(['MSI B450 TOMAHAWK'])

    await choose('Socket', 'AM5')
    expect(await listed()).toEqual(['MSI PRO B650M-A WIFI'])
    expect(screen.queryByRole('checkbox')).not.toBeInTheDocument()
  })
})
