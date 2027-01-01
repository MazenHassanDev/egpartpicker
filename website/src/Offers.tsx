import { Trans, useTranslation } from 'react-i18next'
import type { Offer, Product } from './api'

export function Offers({ offers }: { offers: Offer[] }) {
  const { t } = useTranslation()
  if (offers.length === 0) return <p>{t('offer.none')}</p>

  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th scope="col">{t('offer.retailer')}</th>
            <th scope="col">{t('offer.price')}</th>
            <th scope="col">{t('offer.stock')}</th>
            <th scope="col">{t('offer.last_checked')}</th>
            <th scope="col">{t('offer.link')}</th>
          </tr>
        </thead>
        <tbody>
          {offers.map((offer) => (
            <tr key={offer.url}>
              <th scope="row">
                <bdi>{offer.retailer}</bdi>
              </th>
              <td>
                <OfferPrice offer={offer} />
              </td>
              <td>{t(stockOf(offer))}</td>
              <td>
                <Time at={offer.checked_at} />
              </td>
              <td>
                {offer.available && (
                  <a href={offer.url}>{t('offer.view', { retailer: offer.retailer })}</a>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function stockOf(offer: Offer) {
  if (!offer.available) return 'offer.unavailable'
  return offer.in_stock ? 'offer.in_stock' : 'offer.out_of_stock'
}

/** The price that counts for a Product: that of its cheapest Offer in stock, or why there is none. */
export function CountedPrice({ product, offer }: { product: Product; offer: Offer | null }) {
  const { t } = useTranslation()
  if (!offer) {
    const reason = product.offers.length === 0 ? 'offer.none' : 'offer.not_in_stock'
    return <p className="not-known">{t(reason)}</p>
  }

  return (
    <p className="counted-price">
      <OfferPrice offer={offer} />
      <bdi>{offer.retailer}</bdi>
      <span>
        <Trans
          i18nKey="offer.last_checked_at"
          components={{ time: <Time at={offer.checked_at} /> }}
        />
      </span>
    </p>
  )
}

/** An Offer's price, saying so when it may be outdated. */
function OfferPrice({ offer }: { offer: Offer }) {
  const { t } = useTranslation()
  return (
    <span>
      <Price amount={offer.price_egp} />
      {offer.price_is_old && (
        <>
          {' '}
          <span className="old-price">{t('offer.old_price')}</span>
        </>
      )}
    </span>
  )
}

export function Price({ amount }: { amount: Offer['price_egp'] }) {
  const { t, i18n } = useTranslation()
  if (amount === null) return <span className="not-known">{t('offer.no_price')}</span>

  const price = new Intl.NumberFormat(i18n.language, {
    style: 'currency',
    currency: 'EGP',
    trailingZeroDisplay: 'stripIfInteger',
  })
  return <bdi>{price.format(Number(amount))}</bdi>
}

export function Time({ at }: { at: string }) {
  const { i18n } = useTranslation()
  const time = new Intl.DateTimeFormat(i18n.language, { dateStyle: 'medium', timeStyle: 'short' })
  return <time dateTime={at}>{time.format(new Date(at))}</time>
}
