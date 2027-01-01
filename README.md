# Egypt PC Part Picker

Helps people in Egypt put together a compatible PC and see which local stores sell each part, and for how much. `CONTEXT.md` defines the terms used throughout the project.

- `backend/`: Django, with the maintainer's admin and the public API
- `website/`: React and TypeScript, using only the public API

## Run it locally

You need Docker. From the repository root:

```sh
docker compose up
```

The first start takes a few minutes. The database is created and updated automatically.

| What | Address |
|---|---|
| Website | http://localhost:5173 |
| Admin | http://localhost:8000/admin/ |
| API documentation | http://localhost:8000/api/docs |

To log in to the admin, create an account once, in a second terminal:

```sh
docker compose exec backend python manage.py createsuperuser
```

Code changes appear without a restart. After changing dependencies, run `docker compose up --build --renew-anon-volumes`.

`docker compose down` stops everything and keeps the data. Adding `--volumes` also deletes the local database.

## Add Products

In the admin, add a CPU, motherboard, memory kit, graphics card, storage drive, power supply, case or cooler. Leave a spec blank if you cannot confirm it: it is stored as missing, and the website shows "Not known". AM4 and AM5 are already there; add other sockets under Sockets.

To check BIOS support, give each CPU a generation (create them under CPU generations), then list the generations a motherboard supports, and those it never will, at the bottom of its page. A generation that is not listed is Unknown.

A memory kit's capacity is that of the whole kit. An M.2 drive that uses SATA is always at best Unknown, because many M.2 slots do not support one and we do not record which do.

Cooler sockets work the other way round: tick every socket the cooler supports, and the rest count as not supported. With none ticked, its support is Unknown. After adding a socket, go through the coolers that support it.

A case has two radiator sizes, one for 120 mm fans (120, 240, 360, 480) and one for 140 mm fans (140, 280, 420), because a place for one width may not hold the other. Choose "None fits" only when the case is known to hold none.

Link each graphics card to its Chipset (create them under Chipsets), so that visitors can see every card that shares it. A graphics card's power draw is that of the whole card, not the power supply its manufacturer recommends.

### Add many CPUs at once

`backend/catalog/data/cpus.csv` lists Ryzen AM4 and AM5 CPUs with their specs and where each came from. To add them:

```sh
docker compose exec backend python manage.py add_cpus
```

A CPU whose part number you already have is left as it is, so the command can be run again after the file grows. To correct one that was already added, edit it in the admin. If the file has a mistake, nothing is added and the command says what is wrong.

A blank spec is one that could not be confirmed. CPU generations are always left blank, so BIOS support stays Unknown until you set them. Box, Tray and MPK (multipack) versions are separate Products. Whether a Tray version comes with a cooler is left blank, because it can depend on the Retailer.

Listings that clearly sell one of your Products are then [matched automatically](#automatic-matches). The others still wait in the Review queue.

## Compatibility

`backend/compatibility.py` holds every Rule, without Django. It returns reason codes and values; `website/src/locales/` turns each code into text, so a new reason or reminder needs an entry there and in `website/src/api.ts`.

A Product in a list is judged only by the Rules that involve it, so a problem between other parts does not hide it. That includes a power supply that is already too weak for the others, unless it is too weak for this Product alone as well. It takes the place of the Build's Product of the same category, except that a storage drive is added to the others.

Two Rules depend on judgement, so where their Warnings start can be set with environment variables:

| Environment variable | Meaning | Default |
|---|---|---|
| `TIGHT_FIT_MM` | A graphics card with less room to spare than this is a Warning | `10` |
| `POWER_MARGIN_PERCENT` | How much more than the estimated need a power supply should give | `30` |

The estimated need is the CPU's TDP, the graphics card's power draw, and 75 W for everything else. A CPU can draw more than its TDP for a while, which the margin has to cover too.

## Search, filter and sort

The API returns a whole category at once, and the website narrows it down. `website/src/catalog.ts` lists the filters of each category. What a visitor is looking for is kept in the page's address, so it survives a refresh and can be sent to someone else.

A Product with a missing spec is left out when that spec is filtered, and can be found with "Not known". Sorting by price uses the cheapest in-stock Offer, and Products without one come last.

## The Build's price

`backend/catalog/pricing.py` adds up the cheapest in-stock Offer for each part, counting every storage drive. A part without one stays in the Build and is left out of the total, and the website says so. Delivery is not included.

A price last checked more than 7 days ago is labelled "May be outdated", whether it came from a crawl or an upload, and the total lists the parts it applies to. It still counts, and can still be the cheapest. To change the number of days, set the environment variable `OLD_PRICE_DAYS`, which must be at least 1.

## Shared Builds

A visitor can create a link to their Build, such as `/builds/aB3dE6gH9jK2`. It keeps the Build's Products, not their prices, so whoever opens it sees current ones. A shared Build is never changed: a visitor copies it to make changes.

Because of that, once any visitor has shared a Build with a Product in it, that Product cannot be deleted from the admin. If one was entered wrongly, correct it instead.

## Crawl Retailers

```sh
docker compose exec backend python manage.py crawl el-badr
```

This collects El Badr's CPU and motherboard Listings. In the admin, Listings shows each one with its latest price and stock, and Crawl failures shows what could not be read. The crawler follows `robots.txt` and waits at least 5 seconds between pages, so the first crawl takes about 45 minutes and later ones about 4. The first is longer because each new Listing is opened once to look for its part number.

If the Retailer says it is busy, the crawl stops and records it. Wait before trying again; the next crawl continues with the part numbers that are left.

### Every day

Without a name, the command crawls every Retailer in turn. Have a scheduler run `python manage.py crawl` once a day. With cron, for example, at 4 in the morning:

```
0 4 * * * cd /path/to/egpartpicker && docker compose exec -T backend python manage.py crawl
```

One Retailer's failure does not stop the others, and a crawl is stopped after 6 hours. A crawl is successful when it read every category page in full. Otherwise it failed: prices it did read are still updated, all other Offers stay as they were, and the command ends with an error status.

The maintainer is emailed about anything that could not be read. In local development, emails appear in the terminal until you set `SMTP_HOST`. Docker Compose reads the variables below from your shell or a `.env` file next to `compose.yaml`. Retailers in the admin shows when each was last crawled successfully; look there too, because a schedule that stops running sends no email.

An Offer becomes unavailable once enough successful crawls in a row have missed its Listing, and available again as soon as a crawl finds it. [Complete uploads](#upload-saved-pages) count as well.

| Environment variable | Meaning | Default |
|---|---|---|
| `MAINTAINER_EMAIL` | Who is emailed. Without it, nobody is | None |
| `SERVER_EMAIL` | The sender | `crawler@localhost` |
| `SMTP_HOST`, `SMTP_PORT` | The mail server, which must support STARTTLS | `localhost`, `587` |
| `SMTP_USER`, `SMTP_PASSWORD` | Its login | None |
| `MISSED_CRAWLS_BEFORE_UNAVAILABLE` | How many successful crawls or complete uploads must miss a Listing, at least 1 | `3` |

## Upload saved pages

When a Retailer refuses the crawler, you can save its category pages in a browser and upload them instead. This works for all eight of El Badr's categories, though only CPUs and motherboards are crawled so far, and never contacts the Retailer.

1. In Chrome, open an Incognito window, so that you are logged out and the pages hold no personal details.
2. Open the category: [CPUs](https://elbadrgroupeg.store/cpu), [motherboards](https://elbadrgroupeg.store/?path=33), [memory](https://elbadrgroupeg.store/?path=18), [graphics cards](https://elbadrgroupeg.store/?path=24), [storage](https://elbadrgroupeg.store/?path=108), [power supplies](https://elbadrgroupeg.store/?path=57), [cases](https://elbadrgroupeg.store/?path=25) or [coolers](https://elbadrgroupeg.store/?path=62). Under "Show", choose 100 to have fewer pages. Do not filter, and keep the same order and number on every page of a category.
3. Save every page of it with **Save Page As > Webpage, HTML Only**. The file names do not matter. Do the same for any other categories.
4. In the admin, open Listings and choose **Upload saved pages**. Pick the Retailer, set the date you saved the pages, and choose the files of all the categories at once. Each page says which category it belongs to.

The screen then says which files could not be used and why and, for each category, how many Listings were imported and which pages are missing. Everything that could be read is stored, and new Listings wait in the Review queue unless they are [matched automatically](#automatic-matches). The files themselves are not kept.

El Badr's categories are wider than ours: Cooling also has case fans and thermal paste, and RAM has some laptop memory. Ignore those in the Review queue.

To add a missing page, upload the whole category again with it, not that page alone. The other categories do not need to be uploaded again. Each category is judged by itself: its Listings count as missing only when one upload has every page of it, all read in full. A category without pages in the upload is left as it is. Uploading the same pages again is harmless.

An upload counts as the start of the day the pages were saved. It never replaces a newer price, and a crawl on the same day is newer.

An upload does not open each Listing, so new ones have no part number. Their Suggestions rely on the title, and only CPUs can be matched automatically. A crawl adds the part number later, if there is one.

To support another Retailer, write a `PageReader` like the one in `backend/crawl/el_badr.py` and add it to `READERS` in `backend/crawl/uploads.py`. It does not need a crawler.

## Review Listings

New Listings wait in the admin's Review queue, and stay off the website until you decide, unless they are [matched automatically](#automatic-matches):

- **Match** one by opening it, choosing its Product and saving. Its price then appears on that Product as an Offer.
- **Create a Product** with the link on the same screen. The form starts with what the Listing says, and saving it also makes the Match.
- **Ignore** one by ticking Ignored, or several at once with the action above the list, which leaves matched Listings alone. Later crawls do not bring them back.

The queue suggests likely Products for each Listing, best first, and they are at the top of the Product menu. One with the Listing's part number comes first, then those whose names are most like its title. A Suggestion has no effect until you choose it and save, so compare models that differ by a word, such as "OC". `backend/catalog/suggestions.py` decides what is suggested.

To correct a decision, use the queue's Review filter to find the Listing and change it. Clearing both choices returns it to the queue. A matched Product cannot be deleted until its Matches are changed. Every decision is kept, with its time and what was suggested, at the bottom of the Listing's review screen.

### Automatic Matches

A Listing is matched without you only when all of these are true:

- Its part number is the same as exactly one Product's of its category. If it has no part number, its title must fit exactly one Product instead, and [matching by title](#without-a-part-number) must be turned on for its category.
- Its title names the same model as that Product: it has every word of the Product's name, and nothing that suggests another model, such as "OC", or an unfamiliar word right after the model, such as "D4". A title that seems to name a second part also waits.
- Its title does not contradict the version. One that says "Tray" is not matched to a boxed CPU. So add "(Tray)" or "(MPK)" to the name of a CPU that is not boxed.
- Nobody has ever decided about it.

Everything else stays in the Review queue. `backend/catalog/matching.py` holds the rules. When in doubt, they leave a Listing to you.

#### Without a part number

Only CPUs are matched by title so far. Every other category waits in the Review queue until it is added to `MATCHED_BY_TITLE` in `matching.py`, after a trial on real titles. Some of the rules below are written for CPUs, so a new category needs its own.

With no part number to confirm the model, the title has to settle more:

- It must say how the CPU is packaged if it is not boxed. A title that says nothing means the boxed one, so a Tray CPU whose title leaves that out is not matched to the Tray Product. If you have the boxed one as well, it is matched to that by mistake.
- It must not mention another version or part anywhere, such as "WIFI", "RX 6600" or "Gaming PC", nor "Used", nor another CPU or its part number.
- Only the manufacturer may come before the name, unlike in "Cooler for AMD Ryzen 5 5600".

A Retailer that leaves a distinguishing word out of a title can still cause a wrong Match, so check these now and then.

#### When it runs

This runs after every crawl and upload, and after `add_cpus`. A Product you add by hand is compared after the next crawl or upload.

To check them, set the queue's Review filter to "Matched automatically". Change or clear one like any other Match, and that Listing is never matched automatically again.

## Tests

With the services running:

```sh
docker compose exec backend pytest
docker compose exec backend ruff check .
docker compose exec website npm test
docker compose exec website npm run typecheck
```

One browser test covers the main journey, from picking parts to opening the shared link. It starts its own copy of the website and backend, and only uses the database server from Docker Compose, in a separate test database. It runs outside Docker, so it needs [uv](https://docs.astral.sh/uv/) and Node.js 24:

```sh
(cd website && npm ci)
cd backend
uv run --group browser playwright install chromium
DJANGO_SECRET_KEY=test POSTGRES_PORT=5433 POSTGRES_PASSWORD=egpartpicker uv run --group browser pytest browser_tests
```

To use an installed Chrome instead of downloading Chromium, skip the `playwright install` line and set `BROWSER_CHANNEL=chrome`.

GitHub runs the same checks on every pull request.

## Interface text and right-to-left

All website text is in `website/src/locales/`, and TypeScript rejects a key that is not there. Styles use logical properties (`margin-inline`, `text-align: start`), never left or right. To check a screen right-to-left, run this in the browser console:

```js
document.documentElement.dir = 'rtl'
```
