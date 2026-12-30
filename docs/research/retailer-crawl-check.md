# Can we crawl the Retailers?

Findings for [#2](https://github.com/MazenHassanDev/egpartpicker/issues/2), checked on 2026-12-30 from a home connection in Egypt.

## Summary

All eight Retailers on the [store list](https://github.com/MazenHassanDev/egpartpicker/issues/2) were checked. **Recommended for v1: El Badr first, then Alfrensia and Elnekhely.**

| Retailer | Recommendation | CPU / motherboard Listings | Real part numbers | Main reason |
|---|---|---|---|---|
| El Badr | **Use, crawl first** | 146 / 369 | CPUs yes, motherboards sometimes | Allowed, stable during the check, large catalogue |
| Alfrensia | **Use, second** | about 269 / 679 | Yes, in all samples | Best data for Matches, but the site failed to respond 3 times |
| Elnekhely Technology | **Use, third** | 72 / 167 | Often | Allowed, and built much like El Badr |
| Elnour Tech | **Reserve** | 96 / 287 | None found | Openly allows automated reading and has a product feed, but little is in stock |
| Baraka | Not now | 13 / 13 AMD | None found | Tiny range, and its terms page returned server errors |
| Sigma Computer | Ask permission first | 124 / 254 | None found | Likely scraper trap in its category pages |
| Maximum Hardware | Do not use without permission | 42 / 32 AMD | Not checked | Its terms forbid copying, commercial use and public display |
| Compumarts | Do not use without access | Unknown | Unknown | Pages blocked by a Cloudflare challenge |

Listing counts include Intel and out-of-stock Listings. These are recommendations. See [Maintainer decision](#maintainer-decision).

## Method and limits

- Pages were fetched in small numbers with `curl`, with a pause of about 6 seconds between requests to the same Retailer. Each Retailer's `robots.txt` was read before its other pages.
- No path disallowed by `robots.txt` was requested, and no block was bypassed.
- Samples are small: 2-5 Listings per Retailer where Listings were opened, and none for Maximum Hardware or Compumarts. They show where data appears, not how often it is filled in.
- Only a home connection was tested. A hosted crawler may be treated differently.
- Nothing found in the terms is not the same as permission. This is not legal advice.

## El Badr

**Terms:** [Terms & Conditions](https://elbadrgroupeg.store/terms-conditions). They "apply when you browse or order" and say nothing about crawling, automated access or reuse of content. Relevant wording:

> Prices are in Egyptian pounds (EGP) and can change without notice. The price that applies is the one shown when you place the order.

> A product shown on the site can sell out before your order is processed.

**[`robots.txt`](https://elbadrgroupeg.store/robots.txt):** `Crawl-delay: 5`. Category and Listing pages are allowed.

- Sorting, `limit`, filters and `route=product/search` are disallowed, so the crawler must use the default 12 Listings per page.
- `Disallow: /*?page=$` and `/*&page=$` end in `$`, so they only block an empty `page=`. `?page=2` is allowed. The crawler's `robots.txt` parser must support `*` and `$`; Python's built-in one may not read these rules correctly.

**Discovery:** category pages. `/sitemap.xml` returns 404.

| Category | URL | Listings | Pages |
|---|---|---|---|
| CPU | `https://elbadrgroupeg.store/cpu?page=N` | 146 | 13 |
| Motherboard | `https://elbadrgroupeg.store/?path=107_33&page=N` | 369 | 31 |

The same Listing can have several URLs (`/cpu/<slug>`, `/<slug>`, `/<slug>?path=107_33`). Use the JSON-LD `offers.url`, which has no category part, to avoid duplicates.

**Fields:** price and stock are on both category cards and Listing pages. Listing pages also have them in JSON-LD (`offers.price`, `offers.availability`). Out-of-stock Listings stay in the category and still show a price.

| Sample | Price (EGP) | Stock | Part number |
|---|---|---|---|
| Ryzen Threadripper PRO 7985WX | 480,000 | In | `100-100000454WOF`, in `model` |
| Ryzen Threadripper 9970X Tray | 185,000 | In | `100-000001594`, in `model` |
| Ryzen 5 5500F Tray | 5,299 | In | `100-000001905`, in `model` |
| MSI PRO H610M-S DDR4 | 3,999 | In | `911-7E44-013`, only in the visible "MPN:" line |
| ASUS TUF GAMING B850M-PLUS WIFI7 W | 11,999 | In | None; `model` holds the model name |

JSON-LD `sku` and `mpn` were empty in all five. `model` is a part number for the sampled CPUs but a model name for the motherboards.

**Crawl time:** the 44 category pages take about 4 minutes at 5 seconds each, and are enough for price and stock. Opening all 515 Listings for part numbers takes about 43 minutes.

## Elnekhely Technology (backup)

Checked because Compumarts could not be used.

**Terms:** [Terms & Conditions](https://www.elnekhelytechnology.com/terms). They cover changes to the terms, accounts and availability, and say nothing about crawling, automated access or reuse of content. Continued use of the site after a change counts as "irrevocably" accepting the new terms, so they should be rechecked from time to time. Nearest wording on access:

> [The store may] block the Website unannounced or put it out of service for maintenance, modification or improvement thereof

**[`robots.txt`](https://www.elnekhelytechnology.com/robots.txt):** disallows one power supply page. There is no crawl delay; use at least 5 seconds, as for El Badr.

**Discovery:** category pages. A [sitemap index](https://www.elnekhelytechnology.com/sitemap.xml) also exists, but its contents were not checked.

| Category | URL | Listings | Pages |
|---|---|---|---|
| CPU | `https://www.elnekhelytechnology.com/processors?page=N` | 72 | 6 |
| Motherboard | `https://www.elnekhelytechnology.com/motherboards?page=N` | 167 | 14 |

The CPU category also contains accessories, such as Thermalright contact frames. These need to be ignored in review.

**Fields:** price and stock are on category cards, on Listing pages and in JSON-LD. Out-of-stock Listings stay in the category and still show a price.

| Sample | Price (EGP) | Stock | Part number |
|---|---|---|---|
| Ryzen 7 9800X3D | 23,999 | In | `100-100001084WOF`, in `sku` |
| Ryzen 7 5700 Tray | 6,299 | In | `100-100000743`, in `model` |
| MSI B550M PRO-VDH WIFI | 5,899 | In | None; `model` holds the model name |
| ASUS TUF GAMING X870-PLUS WIFI | 17,499 | In | `90MB1IU0-M0EAY0`, in `model` |

The field varies between Listings. On the 9800X3D, `mpn` held `LN152885`, which looks like an internal code, so `mpn` cannot be trusted by name.

## Alfrensia (backup)

**Terms:** no general terms of service found. The [offers terms](https://alfrensia.com/en/alfrensia-friday-terms-and-conditions/) cover promotions, orders and returns, and do not mention crawling. The [privacy policy](https://alfrensia.com/en/privacy-policy/) was not read.

**[`robots.txt`](https://alfrensia.com/robots.txt):** category and Listing pages are allowed. Cart, account, search and feed URLs are disallowed. General crawlers have no crawl delay, but named AI and SEO crawlers are given 10 seconds, so 10 seconds is a polite choice.

**Reliability:** most pages loaded, but 3 requests failed (two HTTP 521 errors and one timeout). The crawler needs retries, and must record these as failures, never as out of stock.

**Discovery:** category pages. `robots.txt` lists a sitemap, but it failed both times.

| Category | URL | Listings | Pages |
|---|---|---|---|
| CPU | `https://alfrensia.com/en/product-category/processor/page/N/` | about 269 | 14 |
| Motherboard | `https://alfrensia.com/en/product-category/motherboard/page/N/` | about 679 | 34 |

Counts are estimated from 20 Listings per page and the size of the last page. At 10 seconds each, the 48 pages take about 8 minutes.

**Fields:** price and stock are on category cards and in the Listing page's JSON-LD. Out-of-stock Listings stay at the end of the category.

| Sample | Price (EGP) | Stock | Part number |
|---|---|---|---|
| Ryzen 5 5500 | 4,749 | In | `100-100000457BOX`, in the visible "Part Number" row |
| Ryzen 5 5600X Tray | 5,899 | In | `100-000000065`, in the visible "MPN" row; barcode in JSON-LD `gtin` |
| ASUS Prime B550-Plus | 5,999 | In | `90MB14U0-M0EAY0`, in JSON-LD `mpn`; barcode in `gtin` |

The `sku` field is sometimes the barcode and sometimes an internal code.

## Elnour Tech (backup)

**Terms:** no terms of service found, but the site publishes explicit guidance for automated clients. From [`auth.md`](https://elnour-tech.com/auth.md):

> Browsing, search and product data are public. None of these needs an account, an API key or OAuth

It lists the product feed among these and says they are rate-limited. This is the clearest permission to read of any Retailer checked.

**[`robots.txt`](https://elnour-tech.com/robots.txt):** category pages, Listing pages and the feed are allowed, with no crawl delay. `/api/` is disallowed for general crawlers, and the agent API is allowed only for named AI agents, so use the feed.

**Discovery:** the [product feed](https://elnour-tech.com/feed/google-merchant-en.xml) is one download with 3,561 items, including price, sale price and stock. It has two gaps:

- Nearly all parts share the category "Computer Components", so [CPU](https://elnour-tech.com/en/product-category/pc-parts/processors/) (96) and [motherboard](https://elnour-tech.com/en/product-category/pc-parts/motherboards/) (287) category pages are still needed to sort them.
- Listings with options are simplified. The Ryzen 5 5500 is 4,999 EGP in the feed, while its page advertises "from EGP 4,499".

**Stock:** only 142 of the 1,656 "Computer Components" items were in stock. This is why it is a reserve.

| Sample | Price (EGP) | Stock | Feed `mpn` |
|---|---|---|---|
| Ryzen 5 5500 | 4,999 | In | `2120` |
| ASUS PRIME B450M-K II | 4,099 | In | `1418` |

`mpn` holds the Retailer's internal number, not a manufacturer part number.

## Baraka (backup)

**Terms:** the [terms page](https://barakacomputer.net/terms-condition/) returned a database error on both tries, so they are unread.

**[`robots.txt`](https://barakacomputer.net/robots.txt):** category and Listing pages are allowed, with no crawl delay. Filters, sorting and search are disallowed. The sitemap also returned an error twice.

**Discovery:** category pages, for example [CPU](https://barakacomputer.net/product-category/cpu/) and [AMD motherboard](https://barakacomputer.net/product-category/amd-motherboard/). Each showed one page of 13 Listings, all in stock.

**Fields:** price and stock are in the Listing page's JSON-LD.

| Sample | Price (EGP) | Stock | JSON-LD `sku` |
|---|---|---|---|
| Ryzen 5 7500X3D | 13,250 | In | `AMD-7500X3D-RYZEN-5-BOX` |
| Core Ultra 5 250K Plus | 12,999 to 13,500 | In | `22719` |

Some Listings have a price range, with options such as "CPU only" and "Full PC". A crawler could easily store the wrong price.

## Maximum Hardware (backup)

**Terms:** [Terms & Conditions](https://maximumhardware.store/terms). They allow only "personal, non-commercial transitory viewing" and say you may not:

> modify or copy the materials; use the materials for any commercial purpose, or for any public display (commercial or non-commercial)

A public price site appears to conflict with this, so do not crawl without written permission. No individual Listing was opened.

**[`robots.txt`](https://maximumhardware.store/robots.txt):** no restrictions and no crawl delay. The terms are the obstacle.

**Discovery:** [CPU](https://maximumhardware.store/processors) (42) and [AMD motherboard](https://maximumhardware.store/motherboards/amd-motherboards) (32) category pages, plus a sitemap. Fields were not checked further.

## Sigma Computer

**Terms:** none found. The homepage links only to privacy, return, shipping and warranty policies. The [privacy policy](https://www.sigma-computer.com/en/pages/privacy-policy) was read and does not mention crawling. The [return](https://www.sigma-computer.com/en/pages/return-policy), [shipping](https://www.sigma-computer.com/en/pages/shipping-policy) and [warranty](https://www.sigma-computer.com/en/pages/warranty-policy) policies do not mention it either.

**[`robots.txt`](https://www.sigma-computer.com/robots.txt):** category, search and Listing pages are allowed for general crawlers, with no crawl delay. `/api/` and `*.json` are disallowed, so the crawler must read HTML.

**Likely scraper trap:** all five category pages fetched contained a "Lenovo Legion Pro 7 16IRX10H RTX 5080" laptop at 10,728 EGP, inside both the CPU and motherboard categories. In the page data it sits in a field named `decoy`, separate from the real Listings, and its image URL contains the visitor's IP address. Its link was not opened. This suggests Sigma is trying to detect scrapers, even though `robots.txt` allows crawling. We should ask Sigma for permission rather than build a crawler that avoids the trap.

**Discovery**, if they agree: category pages, which redirect to `/en/search` with a category filter and accept `?page=N`.

| Category | URL | Listings |
|---|---|---|
| CPU | `https://www.sigma-computer.com/en/category/9f503b67-b433-4434-8879-ebd003dce713` | 124 |
| Motherboard | `https://www.sigma-computer.com/en/category/9f503b04-6f11-402e-864c-9a3286af46ba` | 254 |

The counts come from a page field misleadingly named `totalPages`. For CPUs it agrees with page 8, the last page at 16 per page, holding 12 Listings. The motherboard count was not confirmed this way. The [item sitemap](https://sigma-computer.com/en/item/sitemap.xml) has exactly 2,000 entries, English and Arabic combined, and far fewer motherboards than the category, so it looks incomplete.

**Fields:** price and stock are on category cards and in the Listing page's JSON-LD, which also has specs. Out-of-stock Listings remain visible with a price.

| Sample | Price (EGP) | Stock | JSON-LD `mpn` |
|---|---|---|---|
| Ryzen 5 5500F Tray | 5,399 | In | `5-5500F-TRAY` |
| Core Ultra 5 250K Plus Tray | 13,600 | In | `5-250K-PLUS` |
| Gigabyte B550M K DDR4 | 4,849 | In | `Gigabyte-B550M-K` |
| MSI PRO B850M-A WIFI | 8,950 | Out | `PRO B850M-A WIFI` |

`mpn` always equalled the Retailer's own SKU. None of these are real manufacturer part numbers, so Matches would rely on titles.

## Compumarts

**Access:** the homepage, `/sitemap.xml` and `/agents.md` all returned HTTP 403 with a Cloudflare "Verifying your connection" challenge. Only `robots.txt` loaded. The homepage had loaded normally earlier the same day, according to the note on #2, so the challenge may depend on the client or on timing. Only `curl` was tried, but a Scrapy crawler would probably be challenged too, since it does not run JavaScript. We should not try to get past the challenge.

**Terms:** not read, because the pages are blocked. `robots.txt` points to [Shopify's terms](https://www.shopify.com/legal/terms), which were not reviewed. The maintainer can look for the Retailer's own terms in a browser.

**[`robots.txt`](https://www.compumarts.com/robots.txt):** `/products/` and `/collections/` pages are allowed, with no crawl delay. Sorted and multi-filter collection URLs are disallowed. It asks automated agents to use Shopify's own agent interfaces.

**Discovery and fields:** unknown. `robots.txt` lists a sitemap, but it is blocked. No Listings could be checked.

## What this means for the crawler

- Never treat a field named `mpn` as a real part number without checking. Store what was found and where, and let the maintainer confirm it in the Match.
- Part numbers were missing for one sampled motherboard at both El Badr and Elnekhely, and for every Sigma, Elnour Tech and Baraka sample, so the part number must stay optional on a Listing.
- An out-of-stock Listing still has a price, so read stock separately.
- El Badr and Elnekhely both appear to run OpenCart with similar page markup, so their crawlers may be able to share code.

## Maintainer decision

Decided by the maintainer on 2026-12-30, following the recommendations above.

| Retailer | OK to crawl? |
|---|---|
| El Badr | Yes, first |
| Alfrensia | Yes, second |
| Elnekhely Technology | Yes, third |
| Elnour Tech | Not in v1; kept in reserve |
| Baraka | No |
| Maximum Hardware | No, unless it gives permission |
| Sigma Computer | No, unless it gives permission |
| Compumarts | No, unless it gives access |

**First Retailer to crawl:** El Badr

Alfrensia and Elnekhely replace Sigma Computer and Compumarts in #1. The maintainer still needs to confirm the Retailers' official addresses.
