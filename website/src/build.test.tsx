import { act, cleanup, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, test, vi } from 'vitest'
import { b650, publicApiIsDown, publicApiReturns, ryzen, visit } from './test/website'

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

const build = (cpu: unknown, motherboard: unknown, compatibility: unknown = null) => ({
  parts: { cpu, motherboard },
  compatibility,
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
