import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

export function NotFound() {
  const { t } = useTranslation()
  return (
    <>
      <h1>{t('status.not_found')}</h1>
      <Link to="/">{t('status.back_home')}</Link>
    </>
  )
}

/** What to show while there is no data, for whatever reason. */
export function NoData({ status }: { status: 'loading' | 'not_found' | 'failed' }) {
  const { t } = useTranslation()
  if (status === 'not_found') return <NotFound />
  if (status === 'failed') return <p role="alert">{t('status.failed')}</p>
  return <p role="status">{t('status.loading')}</p>
}
