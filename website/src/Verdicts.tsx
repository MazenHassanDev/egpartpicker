import { useTranslation } from 'react-i18next'
import type { Outcome, Verdict } from './api'

export function OutcomeLabel({ outcome }: { outcome: Outcome }) {
  const { t } = useTranslation()
  return <strong className={`outcome ${outcome}`}>{t(`outcome.${outcome}`)}</strong>
}

/** Why a Rule reached its verdict, in words. */
export function Reason({ verdict }: { verdict: Verdict }) {
  const { t } = useTranslation()
  const values = Object.fromEntries(
    Object.entries(verdict.values).map(([name, value]) => [name, isolated(value)]),
  )
  return t(`reason.${verdict.reason}`, values)
}

/** Keeps "7D77v1D" in order within a right-to-left sentence, as <bdi> does for elements. */
export const isolated = (value: string | null) => value && `\u2068${value}\u2069`
