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

## Put it online

[docs/deployment.md](docs/deployment.md) explains how the live site is set up for free, updated, backed up and restored.

## Add Products

In the admin, add a CPU, motherboard, memory kit, graphics card, storage drive, power supply, case or cooler. Leave a spec blank if you cannot confirm it: it is stored as missing, and the website shows "Not known". AM4, AM5, LGA1200, LGA1700, LGA1851, sTR5 and sWRX8 are already there; add other sockets under Sockets.

To check BIOS support, give each CPU a generation (create them under CPU generations), then list the generations a motherboard supports, and those it never will, at the bottom of its page. A generation that is not listed is Unknown.

A memory kit's capacity is that of the whole kit. An M.2 drive that uses SATA is always at best Unknown, because many M.2 slots do not support one and we do not record which do.

Cooler sockets work the other way round: tick every socket the cooler supports, and the rest count as not supported. With none ticked, its support is Unknown. After adding a socket, go through the coolers that support it.

A case has two radiator sizes, one for 120 mm fans (120, 240, 360, 480) and one for 140 mm fans (140, 280, 420), because a place for one width may not hold the other. Choose "None fits" only when the case is known to hold none.

Link each graphics card to its Chipset (create them under Chipsets), so that visitors can see every card that shares it. A graphics card's power draw is that of the whole card, not the power supply its manufacturer recommends.

### Add many Products at once

`backend/catalog/data/` has one file for each category that can be added this way, so far `cpus.csv` (Ryzen, Threadripper and Intel CPUs), `motherboards.csv`, `memory.csv`, `graphics_cards.csv`, `storage.csv` (internal drives), `power_supplies.csv`, `cases.csv` and `coolers.csv`. To add the Products in all of them:

```sh
docker compose exec backend python manage.py add_products
```

Run it again whenever a file changes. A Product whose part number you already have only gets its blank specs filled in. Their sources are then added to its own. What is already there is never changed, whether you or an earlier run entered it, so correct a wrong value in the admin as well as in the file. If any file has a mistake, nothing is added and the command says which line is wrong.

Listings that clearly sell one of your Products are then [matched automatically](#automatic-matches). The others still wait in the Review queue.

#### The files

- Leave a spec blank unless the manufacturer states it, or two independent sources agree. `sources` holds the links, separated by spaces.
- `socket` must already exist in the admin. Choices, such as `Micro-ATX`, are written as in the admin. Yes-or-no specs are `yes` or `no`.
- `boost_clock_mhz` is the highest the manufacturer advertises, such as 6000 for the Core i9-14900K.
- `part_number` is the manufacturer's own, without what a Retailer adds to it, such as the `SRN47` in `BX8071514400FSRN47`. That Listing then waits in the Review queue.
- The `name` in `memory.csv` has everything that tells one kit from another, in this order: `Vengeance RGB 32GB (2x16GB) DDR5-6000 CL36 Black`. Matching by title compares it with the title, so leave the colour out if it is not clear. Add `AMD EXPO` only if the manufacturer also sells the kit without it. `speed_mts` and `cas_latency` are those of the fastest profile. Some manufacturers sell one kit under several part numbers. Each is its own Product, even if the names are the same.
- `chipset` in `graphics_cards.csv` is without the manufacturer and memory, such as `RTX 5060 Ti` or `RX 9070 XT`. A new one is created and listed, as a CPU generation is. The `name` has the series, Chipset and memory, then `OC` and the colour if the card has them: `Dual RTX 5060 Ti 16GB OC White`. `length_mm` is rounded up. `power_watts` is that of the whole card.
- The `name` in `storage.csv` has everything that tells one drive from another: the model, the capacity and, if it has one, `with Heatsink`, such as `Black SN850X 1TB with Heatsink`. `storage_type` is `SSD` or `HDD`, and `connection` is `M.2`, `M.2 SATA` or `SATA`.
- The `name` in `power_supplies.csv` is the model, then the wattage, efficiency rating, modularity, ATX version and `White`, as far as each is known: `Elite Gold 850W Gold Fully Modular ATX3.1`, or `NeoECO NE1000G M ATX3.0 1000W Gold Fully Modular White`. Put the ATX version in the model instead if the manufacturer's name has it there, or if it tells two versions apart. A title then has to state it.
- The `name` in `cases.csv` has everything that tells one case from another, ending with the colour: `Prime AP303 Mesh Black`. Write `TG` for tempered glass. Leave the colour out if the manufacturer does, as Antec does for its black cases. If two versions share a name, add the year, as in `H5 Flow RGB (2024) Black`. Where the manufacturer's part number is not confirmed, `part_number` is its name for the model. `largest_motherboard` is `E-ATX` only if a board of 305 x 277 mm fits. Leave it blank if the manufacturer supports E-ATX only under conditions. Lengths and heights are rounded down. Leave a radiator size blank if the manufacturer does not mention that kind of fan. `0` means that it says none fits.
- The `name` in `coolers.csv` has everything that tells one cooler from another: the model, radiator size, lighting, display and colour, as far as the manufacturer's name has them: `MasterLiquid ATMOS II LCD 360 Black`, without "Edition". Leave the colour out if the manufacturer does. `cooler_type` is `air` or `liquid`, `height_mm` is for air coolers, rounded up, and `radiator_mm` for liquid ones, such as `360`. `sockets` is the whole list, separated by semicolons: `AM4; AM5; LGA1200; LGA1700; LGA1851`. Sockets that are missing from it count as not supported, so leave it blank unless the source is clear about AM4, AM5 and the current Intel sockets. A list from before LGA1851 is not enough.
- Box, Tray and MPK (multipack) versions of a CPU are separate Products. Whether a Tray version comes with a cooler is left blank, because it can depend on the Retailer.
- `generation` in `cpus.csv` creates the CPU generations. CPUs share one only if motherboards start supporting them with the same BIOS version. That counts as confirmed when they were launched together and ASUS lists the same version for them on each of the 33 boards that were compared. When in doubt, give a CPU its own: a generation is easy to split in the file, but not in a database that already has it. The command lists the ones it creates, so that you can notice a typing mistake. An Intel or Threadripper CPU has one only if an ASUS page in `motherboards.csv` lists it. The others are blank, so their BIOS support is Unknown. ASUS's pages for LGA1700 boards often list only a few CPUs, so most 12th and 14th Gen ones are among them.
- `bios_support` in `motherboards.csv` comes only from the manufacturer's support page for that exact board. Separate the generations with semicolons: `Ryzen 7000X3D = newer 1409; Ryzen 5 7500F = any`.

| BIOS support | Meaning |
|---|---|
| `any` | Works with every version. Also used when the page asks for the oldest version that was published for the board |
| `newer 1409` | Needs version 1409 or newer |
| `newer` | Needs a newer version, but which one is not known |
| `never` | The manufacturer says it does not work |
| Not listed | Unknown. A CPU missing from the page is left out, because that does not say it never works. So is the Ryzen 5 7500X3D on the boards where ASUS says every version works but asks for a newer one for the similar 7800X3D |

#### Research Products with Claude Code

The `research-products` skill finds out which Products a category's Listings sell. In [Claude Code](https://claude.com/claude-code), in this repository and with the stack running and the Retailer's Listings loaded, type:

```
/research-products motherboard
```

It reads your database, never the Retailer, and researches 50 Listings at a time. It only takes those in stock, unless you ask for the others too:

```
/research-products motherboard, also out of stock
```

A Product does not depend on who sells it, so this lets more Listings match when another Retailer is added, or when these are in stock again. To see what is left without researching it, which changes nothing:

```sh
docker compose exec backend python manage.py listings_to_research motherboard --out-of-stock
```

Each batch is saved in `backend/catalog/data/research/`, so you can stop it and run the same command again: it continues with what is left. That also works later, when there are new Listings.

It ends with a pull request that compares the matcher's picks with the research. Open about 10 of the Listings where both agree before you merge. Merging turns on matching by title for the category. Then load the result:

```sh
docker compose exec backend python manage.py add_products
```

To repeat the comparison yourself, which changes nothing:

```sh
docker compose exec backend python manage.py compare_matches motherboard
```

#### Add a category

To add a category, put its file's name, model and specs in `FILES` in `backend/catalog/management/commands/add_products.py`, and add the file. Numbers, choices and yes-or-no specs need nothing else; a link to something other than a socket, CPU generation or Chipset needs a few lines in `read_spec`. `has_sockets` adds the `sockets` of a cooler.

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

This collects El Badr's Listings in all eight categories. In the admin, Listings shows each one with its latest price and stock, and Crawl failures shows what could not be read. Its laptops, monitors, accessories, bundles and external drives have categories of their own, which are left out. Some external drives are also under Storage; ignore those in the Review queue.

The crawler is careful not to get blocked:

- It follows `robots.txt`, and waits at least 10 seconds between pages. El Badr asks for 5.
- Each crawl opens at most 300 new Listings, once each, to look for their part numbers. All prices are still read every time; the part numbers that are left follow in later crawls.
- A crawl stops when the Retailer refuses a page (HTTP 403, 429 or 503), or after 5 failed pages in a row.
- A Retailer is not crawled again within 20 hours of the last start, even if that crawl failed. Running the command sooner counts as a failed crawl and does not contact the Retailer. Do not get around this to try something out; the tests use saved pages instead.

El Badr has about 250 category pages, which take about 42 minutes, and up to 50 minutes more while there are new Listings to open. The first crawl of all eight categories took 1 hour 32 minutes. Retailers in the admin shows how long the last successful one took.

If the Retailer says it is busy, the crawl stops and records it. When it also says how long to wait, it is not contacted again before then, even if you run the command: that counts as a failed crawl. Retailers in the admin shows the time.

### Every day

Without a name, the command crawls every Retailer in turn. Have a scheduler run `python manage.py crawl` once a night. El Badr has refused crawlers during the day, and each time asked them to come back at 23:00 Cairo time, so start soon after that. With cron, for example, on a computer set to Cairo time:

```
15 23 * * * cd /path/to/egpartpicker && docker compose exec -T backend python manage.py crawl
```

One Retailer's failure does not stop the others, and a crawl is stopped after 6 hours. A crawl is successful when it read every category page in full. Otherwise it failed: prices it did read are still updated, all other Offers stay as they were, and the command ends with an error status.

The maintainer is emailed about anything that could not be read. In local development, emails appear in the terminal until you set `SMTP_HOST`. Docker Compose reads the variables below from your shell or a `.env` file next to `compose.yaml`. Retailers in the admin shows when each was last crawled successfully, and how long that took; look there too, because a schedule that stops running sends no email.

An Offer becomes unavailable once enough successful crawls in a row have missed its Listing, and available again as soon as a crawl finds it. [Complete uploads](#upload-saved-pages) count as well.

| Environment variable | Meaning | Default |
|---|---|---|
| `MAINTAINER_EMAIL` | Who is emailed. Without it, nobody is | None |
| `SERVER_EMAIL` | The sender | `crawler@localhost` |
| `SMTP_HOST`, `SMTP_PORT` | The mail server, which must support STARTTLS | `localhost`, `587` |
| `SMTP_USER`, `SMTP_PASSWORD` | Its login | None |
| `MISSED_CRAWLS_BEFORE_UNAVAILABLE` | How many successful crawls or complete uploads must miss a Listing, at least 1 | `3` |
| `LISTINGS_OPENED_PER_CRAWL` | How many new Listings each crawl may open for a part number | `300` |
| `HOURS_BETWEEN_CRAWLS` | How long after a crawl of a Retailer started the next one may start | `20` |

## Upload saved pages

When a Retailer refuses the crawler, you can save its category pages in a browser and upload them instead. This works for all eight of El Badr's categories, and never contacts the Retailer.

1. In Chrome, open an Incognito window, so that you are logged out and the pages hold no personal details.
2. Open the category: [CPUs](https://elbadrgroupeg.store/cpu), [motherboards](https://elbadrgroupeg.store/?path=33), [memory](https://elbadrgroupeg.store/?path=18), [graphics cards](https://elbadrgroupeg.store/?path=24), [storage](https://elbadrgroupeg.store/?path=108), [power supplies](https://elbadrgroupeg.store/?path=57), [cases](https://elbadrgroupeg.store/?path=25) or [coolers](https://elbadrgroupeg.store/?path=62). Under "Show", choose 100 to have fewer pages. Do not filter, and keep the same order and number on every page of a category.
3. Save every page of it with **Save Page As > Webpage, HTML Only**. The file names do not matter. Do the same for any other categories.

   For storage, also save every page of its subcategories: [Hard](https://elbadrgroupeg.store/?path=108_34), [SSD](https://elbadrgroupeg.store/?path=108_34_78), [Internal](https://elbadrgroupeg.store/?path=108_34_76) and [External](https://elbadrgroupeg.store/?path=108_34_77). The Storage page leaves out some of their drives.
4. In the admin, open Listings and choose **Upload saved pages**. Pick the Retailer, set the date you saved the pages, and choose the files of all the categories at once. Each page says which category it belongs to.

The screen then says which files could not be used and why and, for each category, how many Listings were imported and which pages are missing. Everything that could be read is stored, and new Listings wait in the Review queue unless they are [matched automatically](#automatic-matches). The files themselves are not kept.

El Badr's categories are wider than ours: Cooling also has case fans and thermal paste, and RAM has some laptop memory. Ignore those in the Review queue.

To add a missing page, upload the whole category again with it, not that page alone. The other categories do not need to be uploaded again. Each category is judged by itself: its Listings count as missing only when one upload has every page of it, all read in full. For storage, that includes every page of its subcategories. A category without pages in the upload is left as it is. Uploading the same pages again is harmless.

An upload counts as the start of the day the pages were saved. It never replaces a newer price, and a crawl on the same day is newer.

An upload does not open each Listing, so new ones have no part number. Their Suggestions and automatic Matches rely on the title. A crawl adds the part number later, if there is one.

To support another Retailer, write a `PageReader` like the one in `backend/crawl/el_badr.py` and add it to `READERS` in `backend/crawl/uploads.py`. It does not need a crawler.

## Review Listings

New Listings wait in the admin's Review queue, and stay off the website until you decide, unless they are [matched automatically](#automatic-matches):

- **Match** one by opening it, choosing its Product and saving. Its price then appears on that Product as an Offer.
- **Create a Product** with the link on the same screen. The form starts with what the Listing says, and saving it also makes the Match.
- **Ignore** one by ticking Ignored, or several at once with the action above the list, which leaves matched Listings alone. Later crawls do not bring them back.

The queue suggests likely Products for each Listing, best first, and they are at the top of the Product menu. One with the Listing's part number comes first, then those whose names are most like its title. A Suggestion has no effect until you choose it and save, so compare models that differ by a word, such as "OC". `backend/catalog/suggestions.py` decides what is suggested.

To correct a decision, use the queue's Review filter to find the Listing and change it. Clearing both choices returns it to the queue. A matched Product cannot be deleted until its Matches are changed. Every decision is kept, with its time and what was suggested, at the bottom of the Listing's review screen.

### Matches reviewed in a file

`backend/catalog/data/matched_by_hand.csv` holds Matches that were checked outside the queue, each with what was compared, so that they can be reviewed in a pull request. After merging, make them with:

```sh
docker compose exec backend python manage.py match_by_hand
```

They count as your own decisions. A Listing that has changed since, or that already has a decision, is skipped, so it is safe to run again.

### Automatic Matches

A Listing is matched without you only when all of these are true:

- Its part number is the same as exactly one Product's of its category. If it has no part number, its title must fit exactly one Product instead, and [matching by title](#without-a-part-number) must be turned on for its category.
- Its title names the same model as that Product ([motherboards, memory, graphics cards, storage drives, power supplies, cases and coolers](#without-a-part-number) have their own rules): it has every word of the Product's name, and nothing that suggests another model, such as "OC", or an unfamiliar word right after the model, such as "D4". A title that seems to name a second part also waits.
- Its title does not contradict the version. One that says "Tray" is not matched to a boxed CPU. So add "(Tray)" or "(MPK)" to the name of a CPU that is not boxed.
- Nobody has ever decided about it.

Everything else stays in the Review queue. `backend/catalog/matching.py` holds the rules, `kits.py` those of memory, `cards.py` those of graphics cards, `drives.py` those of storage drives, `power_supplies.py` those of power supplies, `cases.py` those of cases and `coolers.py` those of coolers. When in doubt, they leave a Listing to you.

#### Without a part number

All eight categories can be matched by title. Each was added to `MATCHED_BY_TITLE` in `matching.py` after a trial on real titles, and one that is taken out waits in the Review queue instead. A new category needs its own rules, and [the research skill](#research-products-with-claude-code) does that trial.

With no part number to confirm the model, the title of a CPU has to settle more:

- It must say how the CPU is packaged if it is not boxed. A title that says nothing means the boxed one, so a Tray CPU whose title leaves that out is not matched to the Tray Product. If you have the boxed one as well, it is matched to that by mistake.
- It must not mention another version or part anywhere, such as "WIFI", "RX 6600" or "Gaming PC", nor "Used", nor another CPU or its part number.
- Only the manufacturer may come before the name, unlike in "Cooler for AMD Ryzen 5 5600".

Motherboards have rules of their own, with or without a part number, because their versions differ by one word and long titles mention the same words again. The title has to start with the manufacturer and exactly the words of the name, in any order. What follows, from the first dash or a word such as "AM5" or "Motherboard", may only describe the board. It is not matched if that mentions Wi-Fi and the name does not, or a colour, another motherboard chipset, or another part number. So a board that has Wi-Fi without saying so in its name waits in the queue.

Memory has its own rules as well. The title has to give the memory type, number of modules, capacity, speed, CAS latency and colour, each exactly as in the Product's name, and start with the manufacturer and the rest of the name. So a title without the colour or the number of modules waits in the queue, and so does one that fits two part numbers. If the Product's part number is in the title, the title may leave things out, but not contradict them. With only the Retailer's part number, it may leave out specs, but not a word such as "RGB". A kit that is also sold in an EXPO version, in the same colour, needs a part number if the title does not mention EXPO. Laptop and server memory is never matched.

Graphics cards are read from the start of the title too, up to the first dash, comma or bracket. It has to start with the manufacturer and have exactly the words of the name, apart from ones such as "GeForce" or "Graphics Card". The memory size, "OC" and white have to agree, and the rest of the title must not suggest another version, such as "Ti" or "V2", or give another model number. So a title without the manufacturer, such as one that starts with "AORUS", waits in the queue. So does a Listing whose web address names a version that its title leaves out, such as `white`, `launch-edition` or `o32g`, ASUS's code for OC.

Storage drives have their own rules as well. The title has to start with the manufacturer and exactly the model in the Product's name, and give the same capacity. One that mentions a heatsink is only matched to a name with `with Heatsink`, and one that does not, or says "No Heatsink", to a name without. One that leaves it open, such as "Heatsink Compatible", "Heatsink sold separately", "Heatsink/Low-Profile Option" or "Heat Spreader", waits. It is not matched if it says it is an SSD and the Product is a hard drive, or the other way round, if it says it connects in another way, mentions a word such as "Pro" or "Tray" that the name lacks, says it is not new, or has a part number of another drive, even when the Retailer's part number fits. Portable drives are never matched.

Power supplies have their own rules too, with or without a part number. The title has to start with the model, with or without the manufacturer before it. Any wattage, efficiency rating, modularity, colour or ATX version that it states must agree with the Product's name, and one that the name does not record leaves doubt. An ATX version that the name does not record is accepted only if the title also has the part number. One in the name before the wattage must be in the title. A part number that goes on after the Product's, such as `MPE-A501-AFCAG-3`, is another one, unless only a region such as `-UK` follows. A word that can mean another model, such as "V2" or "SHIFT", has to be in the Product's name. If the manufacturer also has a model with a longer name, such as "GSK850 V2" beside "GSK850", a title with the shorter one waits, unless it has the part number.

Cases have their own rules as well, with or without a part number. The title has to start with the manufacturer and exactly the words of the name, colour included, apart from ones such as "ATX" or "Mid-Tower Case". The colour can also come right after them, as in "Case – White". So cases that differ only in colour, or in "Mesh" or "TG", are never matched to each other, and a title without the colour waits if the name has one. The rest of the title must not mention another colour, or a glass front for a mesh case or the other way round. A case sold together with a power supply or another part waits, because its price is not that of the case alone. Included fans are fine. So does a title with another part number, or with a board size that is not the largest that fits, and one whose description has the words of a longer name, such as "RGB Fans" for the `H6 Flow Black` beside the `H6 Flow RGB Black`.

Coolers have their own rules as well, with or without a part number. The title has to start with the manufacturer, or with AORUS, and its start, up to the first dash, comma, bracket or a word such as "with", must have every word of the name. Any other word there, such as "LCD", "ARGB" or "V2", leaves doubt unless it only describes a cooler, as "Dual Tower" does. The colour may come later. A name without one fits a title without one, or in black unless there is another Product for that, but never one in white. A title without a colour does not fit a name that has one. Any other colour, such as grey, leaves doubt. The radiator size and any printed part number must agree, and a part number that the Product does not have leaves doubt. If a longer name of the same manufacturer fits the whole title too, such as "120 SE ARGB" beside "120 SE", the shorter one is not matched. Nor is it if the description mentions the ARGB, LCD or digital display that only the longer one has. Case fans and thermal paste are never Products here, so they wait until you ignore them.

A Retailer that leaves a distinguishing word out of a title can still cause a wrong Match, so check these now and then.

#### When it runs

This runs after every crawl and upload, and after `add_products`. A Product you add by hand is compared after the next crawl or upload.

To check them, set the queue's Review filter to "Matched automatically". Change or clear one like any other Match, and that Listing is never matched automatically again.

## Tests

With the services running:

```sh
docker compose exec backend pytest
docker compose exec backend ruff check .
docker compose exec website npm test
docker compose exec website npm run typecheck
```

After an update that changes `backend/Dockerfile`, such as the one that added backups, run `docker compose up --build` first.

The backend tests run four at a time. Add `-n 0` to run them one at a time, or another number to change it.

One browser test covers the main journey, from picking parts to opening the shared link. It starts its own copy of the website and backend, and only uses the database server from Docker Compose, in a separate test database. It runs outside Docker, so it needs [uv](https://docs.astral.sh/uv/) and Node.js 24:

```sh
(cd website && npm ci)
cd backend
uv run --group browser playwright install chromium
DJANGO_SECRET_KEY=test DJANGO_DEBUG=1 POSTGRES_PORT=5433 POSTGRES_PASSWORD=egpartpicker uv run --group browser pytest browser_tests
```

To use an installed Chrome instead of downloading Chromium, skip the `playwright install` line and set `BROWSER_CHANNEL=chrome`.

GitHub runs the same checks on every pull request.

## Interface text and right-to-left

All website text is in `website/src/locales/`, and TypeScript rejects a key that is not there. Styles use logical properties (`margin-inline`, `text-align: start`), never left or right. To check a screen right-to-left, run this in the browser console:

```js
document.documentElement.dir = 'rtl'
```
