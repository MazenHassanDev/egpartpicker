import { useTranslation } from 'react-i18next'
import type { Outcome, Verdict } from './api'

export function OutcomeLabel({ outcome }: { outcome: Outcome }) {
  const { t } = useTranslation()
  return <strong className={`outcome ${outcome}`}>{t(`outcome.${outcome}`)}</strong>
}

/** Why a Rule reached its verdict, in words. */
export function Reason({ verdict }: { verdict: Verdict }) {
  const { t } = useTranslation()
  return t(`reason.${verdict.reason}`, verdict.values)
}
