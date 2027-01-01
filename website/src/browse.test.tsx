import { act, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import i18next from 'i18next'
import { afterEach, describe, expect, test } from 'vitest'
import {
  ak400,
  b650,
  fury,
  lancool,
  publicApiIsDown,
  publicApiReturns,
  rm750e,
  ryzen,
  ssd,
  visit,
  windforce,
} from './test/website'

/** The value shown next to a spec's label. */
async function spec(label: string) {
  return (await screen.findByText(label, { selector: 'dt' })).nextElementSibling
}

describe('browsing', () => {
  test('a visitor goes from the home page to a category to a Product', async () => {
    publicApiReturns({ '/api/products?category=cpu': [ryzen], '/api/products/1': ryzen })
    const visitor = userEvent.setup()
    visit('/')

    await visitor.click(screen.getAllByRole('link', { name: 'CPUs' })[0])
    await visitor.click(await screen.findByRole('link', { name: 'AMD Ryzen 5 7600' }))

    expect(await screen.findByRole('heading', { name: 'AMD Ryzen 5 7600' })).toBeVisible()
    expect(screen.getByText('100-100001015BOX')).toBeVisible()
  })

  test('motherboards have their own category', async () => {
    publicApiReturns({ '/api/products?category=motherboard': [b650] })
    visit('/categories/motherboard')

    expect(await screen.findByRole('heading', { name: 'Motherboards' })).toBeVisible()
    expect(await screen.findByRole('link', { name: 'MSI PRO B650M-A WIFI' })).toBeVisible()
  })

  test('memory and storage can be opened from the home page', async () => {
    publicApiReturns({
      '/api/products?category=memory': [fury],
      '/api/products?category=storage': [ssd],
    })
    const visitor = userEvent.setup()
    visit('/')

    await visitor.click(screen.getAllByRole('link', { name: 'Memory' })[0])
    expect(await screen.findByRole('link', { name: 'Kingston FURY Beast 32GB' })).toBeVisible()
    await visitor.click(screen.getByRole('link', { name: 'Storage' }))
    expect(await screen.findByRole('link', { name: 'Samsung 990 PRO 2TB' })).toBeVisible()
  })

  test('variants with the same name are told apart by part number', async () => {
    const tray = { ...ryzen, id: 3, part_number: '100-000001015' }
    publicApiReturns({ '/api/products?category=cpu': [ryzen, tray] })
    visit('/categories/cpu')

    expect(await screen.findByRole('cell', { name: '100-100001015BOX' })).toBeVisible()
    expect(screen.getByRole('cell', { name: '100-000001015' })).toBeVisible()
  })

  test('a category without Products says so', async () => {
    publicApiReturns({ '/api/products?category=cpu': [] })
    visit('/categories/cpu')

    expect(await screen.findByText('No Products here yet.')).toBeVisible()
  })
})

describe('specs', () => {
  test('are shown with their units', async () => {
    publicApiReturns({ '/api/products/1': ryzen })
    visit('/products/1')

    expect(await spec('Socket')).toHaveTextContent('AM5')
    expect(await spec('Boost clock')).toHaveTextContent('5.1 GHz')
    expect(await spec('TDP')).toHaveTextContent('65 W')
    expect(await spec('Integrated graphics')).toHaveTextContent('Yes')
    expect(await spec('Cooler included')).toHaveTextContent('No')
  })

  test('of memory and storage are shown with their units', async () => {
    publicApiReturns({ '/api/products/5': fury, '/api/products/6': ssd })
    const { unmount } = visit('/products/5')
    expect(await spec('Capacity')).toHaveTextContent('32 GB')
    expect(await spec('Speed')).toHaveTextContent('6,000 MT/s')
    expect(await spec('Modules')).toHaveTextContent(/^2$/)
    unmount()

    visit('/products/6')
    expect(await spec('Connection')).toHaveTextContent('M.2')
    expect(await spec('Capacity')).toHaveTextContent('2,000 GB')
  })

  test('that are missing are shown as not known, unlike zero', async () => {
    publicApiReturns({ '/api/products/2': b650 })
    visit('/products/2')

    expect(await spec('Maximum memory')).toHaveTextContent('Not known')
    expect(await spec('SATA ports')).toHaveTextContent(/^0$/)
  })
})

describe('the specs of cases and coolers', () => {
  test('show sizes, and tell a case that holds no such radiator from one not known', async () => {
    publicApiReturns({ '/api/products/8': lancool })
    visit('/products/8')

    expect(await spec('Largest motherboard')).toHaveTextContent('E-ATX')
    expect(await spec('Maximum cooler height')).toHaveTextContent('180 mm')
    expect(await spec('Largest radiator (120 mm fans)')).toHaveTextContent('360 mm')
    expect(await spec('Largest radiator (140 mm fans)')).toHaveTextContent('None fits')
  })

  test('list every supported socket, and leave out the size of the other cooler type', async () => {
    publicApiReturns({ '/api/products/9': ak400 })
    visit('/products/9')

    expect(await spec('Type')).toHaveTextContent('Air')
    expect(await spec('Supported sockets')).toHaveTextContent('AM4, AM5')
    expect(await spec('Height')).toHaveTextContent('155 mm')
    expect(await spec('Radiator')).toHaveTextContent('Does not apply')
  })

  test('that are missing are not known', async () => {
    const specs = { cooler_type: 'liquid', sockets: null, height_mm: null, radiator_mm: null }
    publicApiReturns({ '/api/products/9': { ...ak400, specs } })
    visit('/products/9')

    expect(await spec('Type')).toHaveTextContent('All-in-one liquid')
    expect(await spec('Supported sockets')).toHaveTextContent('Not known')
    expect(await spec('Radiator')).toHaveTextContent('Not known')
    expect(await spec('Height')).toHaveTextContent('Does not apply')
  })
})

describe('graphics cards and power supplies', () => {
  const ventus = { ...windforce, id: 12, manufacturer: 'MSI', name: 'RTX 5070 VENTUS' }

  test('show their specs with units', async () => {
    publicApiReturns({ '/api/products/10': windforce, '/api/products/11': rm750e })
    const { unmount } = visit('/products/10')
    expect(await spec('Chipset')).toHaveTextContent('RTX 5070')
    expect(await spec('Memory')).toHaveTextContent('12 GB')
    expect(await spec('Length')).toHaveTextContent('282 mm')
    expect(await spec('Power draw')).toHaveTextContent('250 W')
    unmount()

    visit('/products/11')
    expect(await spec('Wattage')).toHaveTextContent('750 W')
  })

  test('a visitor goes from a graphics card to every one with its Chipset, and back to all', async () => {
    const radeon = { ...windforce, id: 13, name: 'RX 9070 GAMING', specs: { ...windforce.specs, chipset: 'RX 9070' } }
    publicApiReturns({
      '/api/products/10': windforce,
      '/api/products?category=graphics_card': [windforce, ventus, radeon],
    })
    const visitor = userEvent.setup()
    visit('/products/10')

    await visitor.click(await screen.findByRole('link', { name: /^See every .*RTX 5070.* graphics card$/ }))

    expect(await screen.findByRole('heading', { name: /RTX 5070.* graphics cards$/ })).toBeVisible()
    expect(await screen.findByRole('link', { name: 'MSI RTX 5070 VENTUS' })).toBeVisible()
    expect(screen.queryByRole('link', { name: 'Gigabyte RX 9070 GAMING' })).not.toBeInTheDocument()

    await visitor.selectOptions(screen.getByRole('combobox', { name: 'Chipset' }), 'Any')
    expect(await screen.findByRole('link', { name: 'Gigabyte RX 9070 GAMING' })).toBeVisible()
  })

  test('the Chipset in the list leads to the cards that share it', async () => {
    publicApiReturns({ '/api/products?category=graphics_card': [windforce] })
    visit('/categories/graphics_card')

    expect(await screen.findByRole('link', { name: 'RTX 5070' })).toHaveAttribute(
      'href',
      '/categories/graphics_card?chipset=RTX+5070',
    )
  })

  test('a graphics card whose Chipset is not known does not offer others', async () => {
    const specs = { ...windforce.specs, chipset: null }
    publicApiReturns({ '/api/products/10': { ...windforce, specs } })
    visit('/products/10')

    expect(await spec('Chipset')).toHaveTextContent('Not known')
    expect(screen.queryByRole('link', { name: /See every/ })).not.toBeInTheDocument()
  })
})

describe('Offers', () => {
  const offer = {
    retailer: 'El Badr',
    price_egp: '12999.00',
    price_is_old: false,
    available: true,
    in_stock: true,
    checked_at: '2026-12-30T10:00:00Z',
    url: 'https://elbadrgroupeg.store/amd-ryzen-5-7600',
  }
  const offerFrom = async (retailer: string) =>
    within(await screen.findByRole('row', { name: new RegExp(retailer) }))

  test('show the Retailer, price, stock and when they were checked, and lead to its page', async () => {
    publicApiReturns({ '/api/products/1': { ...ryzen, offers: [offer] } })
    visit('/products/1')

    const row = await offerFrom('El Badr')
    expect(row.getByRole('cell', { name: /^EGP\s12,999$/ })).toBeVisible()
    expect(row.getByRole('cell', { name: 'In stock' })).toBeVisible()
    const checked = row.getByText(/Dec 30, 2026/)
    expect(checked).toHaveAttribute('datetime', '2026-12-30T10:00:00Z')
    expect(row.getByRole('link', { name: 'View at El Badr' })).toHaveAttribute('href', offer.url)
  })

  test('that are out of stock say so, with or without a price', async () => {
    const offers = [
      { ...offer, price_egp: '12999.50', in_stock: false },
      { ...offer, retailer: 'Another', url: 'https://example.com/1', price_egp: null, in_stock: false },
    ]
    publicApiReturns({ '/api/products/1': { ...ryzen, offers } })
    visit('/products/1')

    const priced = await offerFrom('El Badr')
    expect(priced.getByRole('cell', { name: /^EGP\s12,999\.50$/ })).toBeVisible()
    expect(priced.getByRole('cell', { name: 'Out of stock' })).toBeVisible()
    const unpriced = await offerFrom('Another')
    expect(unpriced.getByRole('cell', { name: 'No price shown' })).toBeVisible()
  })

  test('with an old price say that it may be outdated, and still when it was checked', async () => {
    const offers = [
      { ...offer, price_is_old: true },
      { ...offer, retailer: 'Another', url: 'https://example.com/1' },
    ]
    publicApiReturns({ '/api/products/1': { ...ryzen, offers } })
    visit('/products/1')

    const old = await offerFrom('El Badr')
    expect(old.getByRole('cell', { name: /^EGP\s12,999 May be outdated$/ })).toBeVisible()
    expect(old.getByText(/Dec 30, 2026/)).toBeVisible()
    const recent = await offerFrom('Another')
    expect(recent.getByRole('cell', { name: /^EGP\s12,999$/ })).toBeVisible()
  })

  test('that are unavailable keep their last price, without leading to a dead page', async () => {
    const offers = [{ ...offer, available: false, in_stock: false }]
    publicApiReturns({ '/api/products/1': { ...ryzen, offers } })
    visit('/products/1')

    const row = await offerFrom('El Badr')
    expect(row.getByRole('cell', { name: 'No longer listed' })).toBeVisible()
    expect(row.getByRole('cell', { name: /^EGP\s12,999$/ })).toBeVisible()
    expect(row.getByText(/Dec 30, 2026/)).toBeVisible()
    expect(row.queryByRole('link')).not.toBeInTheDocument()
  })

  test('that do not exist yet are not presented as out of stock', async () => {
    publicApiReturns({ '/api/products/1': ryzen })
    visit('/products/1')

    expect(await screen.findByText('We have no prices for this Product yet.')).toBeVisible()
    expect(screen.queryByText('Out of stock')).not.toBeInTheDocument()
  })
})

describe('when something is wrong', () => {
  test.each(['/products/999', '/categories/laptop', '/nowhere'])(
    '%s is reported as not found',
    async (address) => {
      publicApiReturns({})
      visit(address)

      expect(await screen.findByRole('heading', { name: 'Page not found' })).toBeVisible()
    },
  )

  test('a failing API is not presented as an empty category', async () => {
    publicApiIsDown()
    visit('/categories/cpu')

    expect(await screen.findByRole('alert')).toHaveTextContent('could not be loaded')
    expect(screen.queryByText('No Products here yet.')).not.toBeInTheDocument()
  })
})

describe('reading direction', () => {
  afterEach(() => act(() => i18next.changeLanguage('en')))

  test('follows the language', async () => {
    publicApiReturns({})
    visit('/')
    expect(document.documentElement).toHaveAttribute('dir', 'ltr')

    await act(() => i18next.changeLanguage('ar'))

    expect(document.documentElement).toHaveAttribute('dir', 'rtl')
    expect(document.documentElement).toHaveAttribute('lang', 'ar')
  })
})
