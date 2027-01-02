# The live site

Set up for a portfolio with few visitors, at no monthly cost. Prices and limits were checked on 2027-01-02; the comparison is in [#9](https://github.com/MazenHassanDev/egpartpicker/issues/9).

| Part | Where | Free plan's main limit |
|---|---|---|
| Website | [Render](https://render.com/docs/free) static site | 5 GB of traffic a month, shared with the API |
| API and admin | Render web service | Sleeps after 15 minutes without visitors, and takes about a minute to wake |
| Database | [Neon](https://neon.com/docs/introduction/plans) | 1 GB, and 100 compute-hours a month. Past those it stops until the next month |
| Nightly crawl and backup | GitHub Actions | May start late or miss a night. Stops after 60 days without repository activity |
| Backups | [Cloudflare R2](https://developers.cloudflare.com/r2/pricing/) | 10 GB |

`render.yaml` describes the two Render services, and `.github/workflows/nightly.yml` the crawl and backup.

## Set it up

Do this once. Type the passwords and keys only where a step says so. Never put them in a file that is committed: the repository is public, and so are the logs of its workflows, although GitHub hides the secrets themselves in them. An error could still show the database's host name or user name, but not its password.

### 1. Database

1. In [Neon](https://neon.com), create a project with **Postgres 18**, in Frankfurt if it is offered.
2. Under **Connect**, turn **connection pooling off**, because backups need a direct connection. Copy the address, which starts with `postgresql://`. This is `DATABASE_URL`.

### 2. Backup storage

1. In Cloudflare, open **R2** and create a bucket, such as `egpartpicker-backups`. Leave public access off: the backups hold your admin account.
2. Create an R2 API token with **Object Read & Write**, for this bucket only. Note its access key ID, its secret, and the endpoint, `https://<account id>.r2.cloudflarestorage.com`.

### 3. Copy your local data

This puts your Products, Matches and price checks online. In the repository root, with the local stack running:

```sh
docker compose up --build --detach

export R2_ENDPOINT=... R2_BUCKET=... R2_ACCESS_KEY_ID=...
read -rs R2_SECRET_ACCESS_KEY && export R2_SECRET_ACCESS_KEY
read -rs DATABASE_URL && export DATABASE_URL

docker compose run --rm backend python manage.py backup_database
docker compose run --rm -e DATABASE_URL backend python manage.py restore_database <the name it printed>
```

`read -rs` waits for you to paste the value and press Enter, without showing it. Only a command with `-e DATABASE_URL` uses the live database.

Your local admin account is copied too, so give it a long password that you use nowhere else:

```sh
docker compose run --rm -e DATABASE_URL backend python manage.py changepassword <username>
```

### 4. Website and API

1. In [Render](https://render.com), choose **New > Blueprint** and this repository. Paste `DATABASE_URL` when asked. Render makes `DJANGO_SECRET_KEY` itself.
2. Check the address that the API got. If it is not `https://egpartpicker-api.onrender.com`, because someone else has that name, correct it under `routes` in `render.yaml` and merge that.
3. Open the website, and the admin at `/admin/` on the API's address.

### 5. Nightly crawl and backup

On GitHub, under **Settings > Secrets and variables > Actions**, add these secrets:

| Secret | Value |
|---|---|
| `DATABASE_URL` | From step 1 |
| `R2_ENDPOINT`, `R2_BUCKET`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` | From step 2 |
| `MAINTAINER_EMAIL`, `SERVER_EMAIL`, `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD` | Where to report crawl problems, and [the mail server](../README.md#every-day) to send it with |

Then add the **variable** `SITE_IS_LIVE` with the value `true`. Until then, the workflow does nothing.

Without the email secrets, a failed crawl still makes the workflow fail, and GitHub emails you about that if your notification settings allow it. The reasons are under Crawl failures in the admin.

### 6. Check it

- [ ] `http://` addresses of the website and the admin lead to `https://`.
- [ ] Under **Actions > Nightly > Run workflow**, without the crawl, a backup is stored.
- [ ] [That backup can be restored](#restore-a-backup) into an empty database.
- [ ] After 23:00 Cairo time, the same with the crawl ticked says whether El Badr answers GitHub. Run it only once: a Retailer is not crawled again within 20 hours.

## If El Badr refuses GitHub

The crawl stops at the first refusal. Prices it had already read are updated, all other Offers stay as they were, and prices are labelled as old after 7 days. Do not hide where the crawler comes from, or try again and again. Instead:

- [upload saved pages](../README.md#upload-saved-pages) in the live admin, or
- if El Badr still accepts the crawler from your own computer, run it there after 23:00. It uses the live database:

  ```sh
  docker compose run --rm -e DATABASE_URL backend python manage.py crawl
  ```

To stop the nightly crawl but keep the backup, remove `github.event_name == 'schedule' ||` from `nightly.yml`.

## Updates

Merging to `main` updates the website and the API once every check on that commit has passed. If one fails, the live site stays as it was. The nightly workflow counts as a check of the newest commit too, so if you merge while it runs and no update follows, start one in Render with **Manual Deploy**. Each part is only rebuilt when its own folder changed. The database is updated when the API starts. If that fails, the old version keeps running.

## Backups

The newest 30 are kept. They are counted, not aged, so old ones stay if new ones stop being made. To list them, set the R2 variables as in step 3 and run:

```sh
docker compose run --rm backend python manage.py restore_database
```

### Restore a backup

A backup is only restored into an empty database, so this never overwrites anything. Practise it now and then.

1. In Neon, create another database in the same project, and copy its address.
2. Set the R2 variables and `DATABASE_URL` as in step 3, with the new address, and restore:

   ```sh
   docker compose run --rm -e DATABASE_URL backend python manage.py restore_database 2027-01-02-213000.dump
   ```
3. To only practise, check its data in Neon and delete it. To use it, put its address in `DATABASE_URL` in both Render and GitHub.

Neon can also take a database back up to 6 hours, which is quicker after a recent mistake.

## Moving to paid plans

In `render.yaml`, `plan: 0.5c-512mb` keeps the API awake for $7 a month. For another database, restore a backup into it and change `DATABASE_URL`.
