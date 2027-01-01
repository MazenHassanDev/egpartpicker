import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import type {
  Build,
  Category,
  Compatibility,
  Offer,
  Product,
  Reminder,
} from './api'
import { RemoveButton } from './BuildButtons'
import { allowsSeveral, CATEGORIES, fullName } from './catalog'
import { type Chosen, idsIn } from './chosen'
import { CountedPrice, Price } from './Offers'
import { OutcomeLabel, Reason } from './Verdicts'

type BuildDetailsProps = {
  build: Build
  /** What the Build was asked for, which can include Products that no longer exist. */
  chosen: Chosen
  /** Whether it is the visitor's own Build. If not, categories without a part are left out. */
  isEditable: boolean
}

/** A Build's parts, what it lacks, what it costs, and whether it works. */
export function BuildDetails({ build, chosen, isEditable }: BuildDetailsProps) {
  const shown = isEditable
    ? CATEGORIES
    : CATEGORIES.filter((category) => idsIn(chosen, category).length > 0)
  return (
    <>
      {shown.map((category) => (
        <PartSection
          key={category}
          category={category}
          ids={idsIn(chosen, category)}
          products={[build.parts[category]].flat()}
          offers={[build.price.offers[category]].flat()}
          isEditable={isEditable}
        />
      ))}
      <MissingSection missing={build.missing} />
      {build.reminders.length > 0 && <Reminders reminders={build.reminders} />}
      <PriceSection build={build} />
      <CompatibilitySection compatibility={build.compatibility} isEditable={isEditable} />
      <NotCheckedSection />
    </>
  )
}

type PartSectionProps = {
  category: Category
  /** What is chosen: at most one Product, except for storage drives. */
  ids: number[]
  /** The Product with each id, or null if it no longer exists. */
  products: (Product | null)[]
  /** Where the price of each Product comes from. */
  offers: (Offer | null)[]
  isEditable: boolean
}

function PartSection({ category, ids, products, offers, isEditable }: PartSectionProps) {
  const { t } = useTranslation()
  const heading = `part-${category}`

  return (
    <section className="part" aria-labelledby={heading}>
      <h2 id={heading}>{t(`part.${category}`)}</h2>
      {ids.map((id, index) => (
        // The same drive can be there twice, so an id alone is not unique.
        <Part
          key={`${index}-${id}`}
          category={category}
          id={id}
          product={products[index]}
          offer={offers[index]}
          isEditable={isEditable}
        />
      ))}
      {isEditable && (
        <Link to={`/categories/${category}`}>
          {t(
            ids.length === 0
              ? `build.choose.${category}`
              : allowsSeveral(category)
                ? 'build.add_storage'
                : `build.replace.${category}`,
          )}
        </Link>
      )}
    </section>
  )
}

type PartProps = {
  category: Category
  id: number
  product: Product | null
  offer: Offer | null
  isEditable: boolean
}

function Part({ category, id, product, offer, isEditable }: PartProps) {
  const { t } = useTranslation()
  return (
    <div className="chosen">
      {product ? (
        <div>
          <Link to={`/products/${id}`}>
            <bdi>{fullName(product)}</bdi>
          </Link>{' '}
          <bdi>{product.part_number}</bdi>
          <CountedPrice product={product} offer={offer} />
        </div>
      ) : (
        <p>{t('build.no_longer_listed')}</p>
      )}
      {isEditable && (
        <RemoveButton
          category={category}
          id={id}
          name={product ? fullName(product) : t(`part.${category}`)}
        />
      )}
    </div>
  )
}

function MissingSection({ missing }: { missing: Category[] }) {
  const { t, i18n } = useTranslation()
  const names = missing.map((category) => t(`part.${category}`))
  return (
    <section aria-labelledby="missing">
      <h2 id="missing">{t('build.missing')}</h2>
      <p>
        {names.length === 0
          ? t('build.nothing_missing')
          : new Intl.ListFormat(i18n.language, { type: 'unit' }).format(names)}
      </p>
    </section>
  )
}

function Reminders({ reminders }: { reminders: Reminder[] }) {
  const { t } = useTranslation()
  return (
    <section aria-labelledby="reminders">
      <h2 id="reminders">{t('build.reminders')}</h2>
      {reminders.map((reminder) => (
        <p key={reminder}>{t(`reminder.${reminder}`)}</p>
      ))}
    </section>
  )
}

function PriceSection({ build }: { build: Build }) {
  const { t } = useTranslation()
  const { price } = build
  const withOldPrice = productsWithOldPrice(build)
  return (
    <section aria-labelledby="price">
      <h2 id="price">{t('build.price.title')}</h2>
      {price.total_egp !== null ? (
        <>
          <p className="total">
            <Price amount={price.total_egp} />
          </p>
          {price.some_parts_unpriced && <p>{t('build.price.some_parts_unpriced')}</p>}
          {withOldPrice.length > 0 && (
            <>
              <p>{t('build.price.old_prices')}</p>
              <ul>
                {withOldPrice.map((product) => (
                  <li key={product.id}>
                    <bdi>{fullName(product)}</bdi>
                  </li>
                ))}
              </ul>
            </>
          )}
        </>
      ) : (
        <p>
          {t(
            price.some_parts_unpriced
              ? 'build.price.no_part_priced'
              : 'build.price.nothing_to_price',
          )}
        </p>
      )}
      <p>{t('build.price.without_delivery')}</p>
    </section>
  )
}

/** Those whose counted price may be outdated. Several of the same drive are named once. */
function productsWithOldPrice({ parts, price }: Build): Product[] {
  const products = CATEGORIES.flatMap((category) => {
    const offers = [price.offers[category]].flat()
    return [parts[category]].flat().filter((_, index) => offers[index]?.price_is_old)
  }).filter((product) => product !== null)
  return products.filter(
    ({ id }, index) => products.findIndex((product) => product.id === id) === index,
  )
}

type CompatibilitySectionProps = { compatibility: Compatibility | null; isEditable: boolean }

function CompatibilitySection({ compatibility, isEditable }: CompatibilitySectionProps) {
  const { t } = useTranslation()
  return (
    <section aria-labelledby="compatibility">
      <h2 id="compatibility">{t('build.compatibility')}</h2>
      {compatibility === null ? (
        <p>{t(isEditable ? 'build.nothing_to_check' : 'shared.nothing_to_check')}</p>
      ) : (
        <>
          <p role="status">
            <OutcomeLabel outcome={compatibility.outcome} />
          </p>
          <dl className="verdicts">
            {compatibility.verdicts.map((verdict) => (
              <div key={verdict.rule}>
                <dt>{t(`rule.${verdict.rule}`)}</dt>
                <dd>
                  <OutcomeLabel outcome={verdict.outcome} />
                  <p>
                    <Reason verdict={verdict} />
                  </p>
                </dd>
              </div>
            ))}
          </dl>
        </>
      )}
    </section>
  )
}

const NOT_CHECKED = [
  'memory_height',
  'power_connectors',
  'tested_memory',
  'shared_storage_slots',
  'front_radiator',
] as const

function NotCheckedSection() {
  const { t } = useTranslation()
  return (
    <section aria-labelledby="not-checked">
      <h2 id="not-checked">{t('build.not_checked')}</h2>
      <p>{t('build.check_yourself')}</p>
      <ul>
        {NOT_CHECKED.map((item) => (
          <li key={item}>{t(`not_checked.${item}`)}</li>
        ))}
      </ul>
    </section>
  )
}
