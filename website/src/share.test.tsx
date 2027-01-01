import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, test, vi } from 'vitest'
import type { Offer } from './api'
import { b650, publicApiReturns, ryzen, ssd, visit } from './test/website'

const offer: Offer = {
  retailer: 'El Badr',
  price_egp: '3999.00',
  price_is_old: false,
  available: true,
  in_stock: true,
  checked_at: '2026-12-30T02:00:00Z',
  url: 'https://elbadrgroupeg.store/b650',
}

const nothing = {
  cpu: null,
  motherboard: null,
  memory: null,
  graphics_card: null,
  storage: [],
  power_supply: null,
  case: null,
  cooler: null,
}

const build = (parts: object, offers: object = {}, total_egp: string | null = null) => ({
  parts: { ...nothing, ...parts },
  compatibility: null,
  reminders: [],
  missing: ['cooler'],
  price: {
    total_egp,
    offers: { ...nothing, ...offers },
    some_parts_unpriced: true,
  },
})

const shared = build(
  { cpu: ryzen, motherboard: b650, storage: [ssd, ssd] },
  { motherboard: offer, storage: [null, null] },
  '3999.00',
)

const click = async (role: 'link' | 'button', name: string) =>
  userEvent.click(await screen.findByRole(role, { name }))
const part = async (name: string) => within(await screen.findByRole('region', { name }))
const chosen = (parts: object) => localStorage.setItem('build', JSON.stringify(parts))

describe('sharing a Build', () => {
  test('a visitor creates a link to their Build and copies it', async () => {
    chosen({ cpu: 1, storage: [6, 6] })
    publicApiReturns({
      '/api/build?cpu=1&storage=6&storage=6': build({ cpu: ryzen, storage: [ssd, ssd] }),
      'POST /api/shared-builds {"cpu":1,"storage":[6,6]}': { id: 'aB3dE6gH9jK2' },
    })
    userEvent.setup() // Gives the browser a clipboard.
    visit('/build')

    await click('button', 'Create a link')

    const address = 'http://localhost:3000/builds/aB3dE6gH9jK2'
    expect(await screen.findByRole('link', { name: address })).toHaveAttribute('href', address)
    await click('button', 'Copy link')
    expect(await screen.findByText('Copied')).toBeVisible()
    expect(await navigator.clipboard.readText()).toBe(address)
  })

  test('a visitor is told when the link could not be created, and can try again', async () => {
    chosen({ cpu: 1 })
    const responses: Record<string, unknown> = { '/api/build?cpu=1': build({ cpu: ryzen }) }
    publicApiReturns(responses)
    visit('/build')

    await click('button', 'Create a link')

    expect(await screen.findByRole('alert')).toHaveTextContent('The link could not be created.')
    responses['POST /api/shared-builds {"cpu":1}'] = { id: 'aB3dE6gH9jK2' }
    await click('button', 'Create a link')
    expect(await screen.findByRole('link', { name: /aB3dE6gH9jK2/ })).toBeVisible()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  test('an empty Build cannot be shared', async () => {
    publicApiReturns({ '/api/build': build({}) })
    visit('/build')

    await screen.findByRole('region', { name: 'CPU' })
    expect(screen.queryByRole('button', { name: 'Create a link' })).not.toBeInTheDocument()
  })

  test('a Build with a part that is no longer listed has to be changed first', async () => {
    chosen({ cpu: 1, motherboard: 99 })
    publicApiReturns({ '/api/build?cpu=1&motherboard=99': build({ cpu: ryzen }) })
    visit('/build')

    expect(await screen.findByText(/Remove the parts that are no longer listed/)).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Create a link' })).not.toBeInTheDocument()
  })
})

describe('opening a shared Build', () => {
  const responses = {
    '/api/shared-builds/aB3dE6gH9jK2': shared,
    '/api/build?cpu=1&motherboard=2&storage=6&storage=6': shared,
  }

  test('it shows the parts and current price, with no way to change them', async () => {
    publicApiReturns(responses)
    visit('/builds/aB3dE6gH9jK2')

    expect(await screen.findByRole('heading', { level: 1, name: 'Shared Build' })).toBeVisible()
    expect((await part('CPU')).getByRole('link', { name: 'AMD Ryzen 5 7600' })).toBeVisible()
    expect((await part('Storage')).getAllByRole('link', { name: 'Samsung 990 PRO 2TB' })).toHaveLength(2)
    expect((await part('Total price')).getByText(/3,999/)).toBeVisible()
    expect((await part('Still missing')).getByText('Cooler')).toBeVisible()
    expect((await part('Compatibility')).getByText(/there is nothing to compare/)).toBeVisible()
    expect(screen.queryByRole('button', { name: /Remove/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Replace|Choose|Add another/ })).not.toBeInTheDocument()
  })

  test('it says which prices may be outdated', async () => {
    const old = { ...offer, price_is_old: true }
    publicApiReturns({
      '/api/shared-builds/aB3dE6gH9jK2': build({ motherboard: b650 }, { motherboard: old }, '3999.00'),
    })
    visit('/builds/aB3dE6gH9jK2')

    expect((await part('Motherboard')).getByText('May be outdated')).toBeVisible()
    const total = await part('Total price')
    expect(total.getByText(/includes prices that may be outdated/)).toBeVisible()
    expect(total.getByRole('listitem')).toHaveTextContent('MSI PRO B650M-A WIFI')
  })

  test('copying it gives the visitor a Build of their own to change', async () => {
    publicApiReturns(responses)
    visit('/builds/aB3dE6gH9jK2')

    await click('button', 'Copy and change this Build')

    expect(await screen.findByRole('heading', { level: 1, name: 'Your Build' })).toBeVisible()
    expect(await screen.findByRole('button', { name: 'Remove from Build: AMD Ryzen 5 7600' })).toBeVisible()
    expect(JSON.parse(localStorage.getItem('build')!)).toEqual({ cpu: 1, motherboard: 2, storage: [6, 6] })
  })

  test('a visitor with another Build is warned that the copy replaces it', async () => {
    chosen({ cpu: 4 })
    publicApiReturns(responses)
    visit('/builds/aB3dE6gH9jK2')

    const copy = await screen.findByRole('button', { name: 'Copy and change this Build' })
    expect(copy).toHaveAccessibleDescription(/replaces the Build you have now/)
  })

  test.each([
    ['no Build', {}],
    ['the same Build', { storage: [6, 6], motherboard: 2, cpu: 1 }],
  ])('a visitor with %s is not warned', async (_, own) => {
    chosen(own)
    publicApiReturns(responses)
    visit('/builds/aB3dE6gH9jK2')

    await screen.findByRole('button', { name: 'Copy and change this Build' })
    expect(screen.queryByText(/replaces the Build you have now/)).not.toBeInTheDocument()
  })

  test('a link that leads nowhere says so', async () => {
    publicApiReturns({})
    visit('/builds/wrong')

    expect(await screen.findByRole('heading', { name: 'Page not found' })).toBeVisible()
  })

  test('the link is still shown when the browser offers no clipboard', async () => {
    chosen({ cpu: 1 })
    publicApiReturns({
      '/api/build?cpu=1': build({ cpu: ryzen }),
      'POST /api/shared-builds {"cpu":1}': { id: 'aB3dE6gH9jK2' },
    })
    visit('/build')
    const button = await screen.findByRole('button', { name: 'Create a link' })
    await userEvent.click(button)
    await screen.findByRole('link', { name: /aB3dE6gH9jK2/ })
    vi.spyOn(navigator.clipboard, 'writeText').mockRejectedValue(new Error('Not allowed'))

    await click('button', 'Copy link')

    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Copy it yourself'))
  })
})
