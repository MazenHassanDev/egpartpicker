import { act, fireEvent, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { publicApiReturns, publicApiWakesUpAfter, ryzen, visit } from './test/website'

const wait = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms))

const busy = () => new Response('Bad Gateway', { status: 502 })
const loadingPage = () =>
  new Response('<html>Starting…</html>', { headers: { 'Content-Type': 'text/html' } })

describe('a server that was asleep', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  test('is waited for, and the visitor is told why', async () => {
    publicApiWakesUpAfter([busy(), loadingPage(), busy()], {
      '/api/products?category=cpu': [ryzen],
    })
    visit('/categories/cpu')

    await wait(0)
    expect(screen.getByRole('status')).toHaveTextContent('Loading')
    await wait(5_000)
    expect(screen.getByRole('status')).toHaveTextContent('Waking up the server')
    await wait(5_000)
    expect(screen.getByRole('link', { name: 'AMD Ryzen 5 7600' })).toBeVisible()
    expect(screen.queryByText(/Waking up/)).not.toBeInTheDocument()
  })

  test('is waited for when it fell asleep before the visitor shares', async () => {
    const empty = { cpu: null, motherboard: null, memory: null, graphics_card: null }
    const parts = { ...empty, storage: [], power_supply: null, case: null, cooler: null }
    localStorage.setItem('build', '{"cpu":1}')
    publicApiReturns({
      '/api/build?cpu=1': {
        parts: { ...parts, cpu: ryzen },
        compatibility: null,
        reminders: [],
        missing: [],
        price: { total_egp: null, offers: parts, some_parts_unpriced: true },
      },
    })
    visit('/build')
    await wait(0)

    publicApiWakesUpAfter([busy(), busy(), busy()], { '/api/shared-builds': { id: 'aB3dE6gH9jK2' } })
    fireEvent.click(screen.getByRole('button', { name: 'Create a link' }))
    await wait(6_000)
    expect(screen.getByRole('status')).toHaveTextContent('Waking up the server')
    await wait(4_000)
    expect(screen.getByRole('link', { name: /aB3dE6gH9jK2/ })).toBeVisible()
  })

  test('is not waited for forever', async () => {
    publicApiWakesUpAfter(Array.from({ length: 100 }, busy), {})
    visit('/categories/cpu')

    await wait(130_000)
    expect(screen.getByRole('alert')).toHaveTextContent('could not be loaded')
  })
})
