# Egypt PC Part Picker

Helps people in Egypt put together a compatible PC and see which local stores sell each part, and for how much.

## Language

**Product**:
An exact purchasable hardware model, independent of who sells it. A different manufacturer part number means a different Product, even if only the colour or packaging differs, such as a boxed CPU and its Tray version.
_Avoid_: Item, listing

**Chipset**:
The graphics chip that several graphics card Products share, such as "RTX 5070". Performance belongs to the Chipset; size, power connectors and price belong to the Product.
_Avoid_: GPU (ambiguous between the chip and the card), motherboard chipset (always say it in full)

**CPU Generation**:
CPUs that a motherboard starts supporting with the same BIOS version, such as "Ryzen 7000". Split one when some of its CPUs need a newer version.
_Avoid_: Series, family

**Retailer**:
An Egyptian store whose prices we track.
_Avoid_: Shop, vendor, seller

**Offer**:
One Retailer's price and stock status for one Product, as observed at a known time.
_Avoid_: Deal, price entry

**Old price**:
An Offer's price that was last checked more than a set number of days ago, so it may be outdated. It is labelled, but counts like any other.
_Avoid_: Stale price, expired price

**Listing**:
A Retailer's page for something it sells, exactly as found, whether or not we know which Product it is.
_Avoid_: Offer, product page

**Price check**:
What a Listing's price and stock were at one time. Every successful look at a Listing adds one, even when nothing changed. One from an upload has the date the pages were saved. A Match turns a Listing's latest one into an Offer.
_Avoid_: Check (on its own), price history entry

**Successful crawl**:
A crawl of one Retailer that read every page of its categories in full. Only then is a Listing that was not found known to be missing. Any other crawl is a failed one.
_Avoid_: Complete crawl, partial crawl

**Upload**:
Pages of one or more of a Retailer's categories that the maintainer saved in a browser and imported in the admin together. Its Listings and price checks count as if a crawl had found them on the date the pages were saved.
_Avoid_: Manual crawl, import

**Complete upload**:
An upload that had every page of a category and of its subcategories that can be uploaded, all read in full. Only then is a Listing of that category that was not found known to be missing. Each category is judged by itself, so one upload can be complete for some and partial for others. What a partial one did read is still stored.
_Avoid_: Successful upload, full upload

**Unavailable**:
What an Offer is once several successful crawls or complete uploads in a row have missed its Listing. It keeps its last price but cannot be bought. Not the same as out of stock, which the Retailer says itself.
_Avoid_: Removed, expired, deleted

**Match**:
A link stating that a Listing is selling a particular Product, made by the maintainer or automatically. A Listing without one never produces an Offer.
_Avoid_: Mapping, guess

**Automatic Match**:
A Match made without the maintainer, because the Listing's title names the exact model of only one Product, nothing in it or in the Listing's web address suggests another version, any part number it has agrees, and nobody had decided about it. Once the maintainer changes or clears it, the Listing is never matched automatically again.
_Avoid_: Suggestion, auto-approval

**Suggestion**:
A Product that a Listing is probably selling, offered to the maintainer in the review queue. It has no effect until the maintainer makes it a Match.
_Avoid_: Automatic Match (which takes effect by itself), candidate

**Review decision**:
A choice to match a Listing, ignore it, or return it to the review queue. The maintainer makes every one except an automatic Match, which is labelled as such. Every one is kept with its time and the Suggestions shown, and the latest applies.
_Avoid_: Approval, moderation

**Build**:
A user's selection of Products intended to form one PC. It may be incomplete or have compatibility problems.
_Avoid_: Configuration, rig, prebuilt

**Shared Build**:
A copy of a Build that anyone with its link can open. Its Products never change, but its prices are always current. Changing one means copying it into a Build of your own.
_Avoid_: Saved Build, published Build

**Missing category**:
A category that a Build still needs a Product from. A cooler or graphics card is not missing when the CPU is known to come with a cooler or integrated graphics.
_Avoid_: Reminder (a separate note, which explains what a Build seems to lack)

### Compatibility

**Rule**:
One piece of hardware knowledge that judges whether certain Products work together, such as "CPU socket must equal motherboard socket".
_Avoid_: Check, constraint

**Outcome**:
A Rule's verdict on a Build: Compatible, Warning, Unknown or Incompatible. A Build takes the worst Outcome of its Rules, worsening in that order.
_Avoid_: Status, result

**Reminder**:
A note that a Build seems to lack something, such as a cooler. It never changes the Build's Outcome.
_Avoid_: Warning, missing part

**Compatible**:
The known specs satisfy the Rule.

**Warning**:
The known specs satisfy the Rule, but with a caveat worth telling the user.

**Unknown**:
A spec the Rule needs is missing, so no verdict is possible. Never presented as Compatible.

**Incompatible**:
The known specs violate the Rule.
_Avoid_: Error, invalid
