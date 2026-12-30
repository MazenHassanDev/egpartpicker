# Egypt PCPartPicker-Style Project — Notes & Technical Plan

## 1. Project goal

Build a portfolio project inspired by PCPartPicker, adapted for the Egyptian PC hardware market.

The goal is not necessarily to launch a profitable business. The project should demonstrate meaningful engineering skills:

- Backend and API development
- Relational data modeling
- Data ingestion and cleaning
- Hardware compatibility modeling
- Search and optimization algorithms
- Benchmark-based recommendations
- Optional applied AI features

The central user experience is: choose a budget and intended use, receive compatible PC builds, compare component prices from Egyptian retailers, and understand why a build is recommended.

## 2. Main product features

### Initial features
- Browse a structured catalog of PC components.
- Build a PC by selecting one component from each required category.
- Display a live total price.
- Check basic compatibility.
- Flag builds that exceed a user's budget.
- Explain compatibility errors and warnings.

### Later features
- Compare offers for the same physical product across retailers.
- Save and share builds.
- Filter by use case, budget, brand, and performance tier.
- Recommend builds for gaming, productivity, or general use.
- Show benchmark-based performance estimates.
- Track price history and availability.
- Explain recommendations using an LLM grounded in actual catalog and benchmark data.

## 3. Main engineering challenges

### Product data
The hardest real-world challenge may be obtaining accurate, current Egyptian product data.

A robust data model should distinguish:
- **Product:** the physical hardware model, e.g. a specific GPU model.
- **Retailer offer:** a store's listing for that product, including price, stock status, URL, and last-checked timestamp.

If one GPU model is listed by five stores, it is one product with five offers—not five different GPUs.

Product ingestion may involve retailer feeds, permitted APIs, manually curated data, or carefully designed crawlers. Respect retailer terms, robots policies, and applicable law. Store source URLs and timestamps, and mark stale prices rather than presenting them as current.

### Compatibility
Compatibility is not one simple yes/no property. It consists of rules involving different components:
- CPU socket ↔ motherboard socket
- CPU generation/model ↔ motherboard BIOS support
- Motherboard memory support ↔ RAM generation and configuration
- Motherboard form factor ↔ case support
- GPU dimensions ↔ case clearance
- CPU cooler socket support and physical clearance
- PSU capacity and required power connectors
- Storage interface and motherboard support

Some checks are exact; others need warnings or more detailed manufacturer data.

Use four outcomes:
- **Compatible:** the available data supports the combination.
- **Incompatible:** a known requirement is violated.
- **Warning:** likely to work, but there is a caveat or trade-off.
- **Unknown:** there is not enough reliable data to decide.

Do not silently treat missing data as compatibility.

## 4. Rules engine vs. validation engine

These are related but different responsibilities.

### Rules
A rule represents one piece of hardware knowledge.

Examples:
- CPU socket must match motherboard socket.
- RAM type must be supported by the motherboard.
- GPU length must not exceed the case's supported GPU length.

Rules should be small, independently testable functions or classes.

### Validation engine
The validation engine orchestrates the checks:
1. Receives a candidate build.
2. Determines which rules apply.
3. Executes those rules.
4. Collects errors, warnings, and unknowns.
5. Returns one structured compatibility report.

The rules contain the knowledge; the validation engine runs and aggregates them.

Suggested modules:
- `models/` — product and build data models
- `compatibility/rules/` — individual compatibility rules
- `compatibility/engine.py` — rule orchestration
- `services/` — catalog and build services
- `api/` — HTTP endpoints
- `tests/` — unit and integration tests

## 5. Why not replace the compatibility engine with an LLM?

Do not use an LLM as the final authority for exact compatibility.

LLMs can:
- Interpret natural-language requests.
- Extract candidate specifications from product pages.
- Explain compatibility results in plain language.
- Explain trade-offs between two builds.
- Turn a user's vague request into structured constraints.

LLMs can also hallucinate specifications, miss edge cases, and give inconsistent answers. Exact compatibility should be handled by deterministic code using structured, sourced product data.

Recommended hybrid architecture:

`User → LLM interface (optional) → backend services → catalog + recommendation algorithm → compatibility engine → results → LLM explanation (optional)`

The LLM may call backend tools, but the backend remains authoritative.

## 6. How recommendation and optimization work

The recommendation system should not invent hardware. It searches the product catalog and selects combinations that satisfy the user's constraints.

A useful pipeline:

1. **Interpret requirements:** budget, use case, preferred brands, resolution, games, or workloads.
2. **Retrieve candidates:** find relevant CPUs, GPUs, motherboards, RAM, and other parts from the database.
3. **Generate candidate combinations:** explore possible combinations of those products.
4. **Validate compatibility:** reject known-invalid combinations and retain warnings/unknowns.
5. **Apply constraints:** reject builds over budget or otherwise outside the user's requirements.
6. **Estimate performance:** use benchmark data relevant to the workload.
7. **Rank valid builds:** optimize for the user's objective.
8. **Explain results:** show why each build was selected and its compromises.

Example objective:
- Gaming: maximize expected performance in selected games and resolution under a budget.
- Value: maximize performance per Egyptian pound.
- Productivity: optimize relevant CPU/GPU/memory benchmarks.
- Quiet or compact build: include noise, power, and size constraints where reliable data exists.

A simple score such as GPU performance alone is only a teaching example. Real recommendations need workload-specific benchmark data and should consider CPU bottlenecks, resolution, memory, and other factors.

## 7. Improving combination generation for a large catalog

A naive Cartesian product grows extremely quickly.

Illustrative catalog:
- 100 CPUs
- 200 motherboards
- 300 GPUs
- 150 RAM kits
- 100 storage devices
- 100 PSUs
- 100 cases
- 80 coolers

The total is:

`100 × 200 × 300 × 150 × 100 × 100 × 100 × 80 = 72,000,000,000,000,000`

That is 72 quadrillion possible combinations. Generating and validating all of them is wasteful.

### A. Candidate filtering
Use the user's actual requirements to reduce each category before search:
- Budget and intended use
- Required form factor or size
- Relevant performance tier
- Brand preferences, if specified
- Product availability and data quality

Avoid arbitrary filtering that removes potentially good products. Filters should be grounded in user requirements and reliable data.

### B. Compatibility-first generation
Use known relationships to avoid generating obviously impossible pairs.

For example:
- Select an AM5 CPU.
- Only consider motherboards with AM5 support.
- Only consider RAM types supported by the chosen motherboard.
- Then consider cases and PSUs that satisfy the selected components' constraints.

This reduces wasted work.

### C. Order decisions by constraint strength
Choose highly restrictive components early where practical. CPU selection can constrain motherboard socket and BIOS support; motherboard selection constrains memory and form factor; case selection constrains motherboard size and GPU clearance.

This is constraint-based search. The best order can depend on the catalog and user's constraints.

### D. Early pruning / backtracking
As soon as a partial build is already over budget, stop extending that branch. Likewise, stop when a known incompatibility makes the branch impossible.

This avoids spending time selecting storage, PSU, case, and cooler for a build that has already failed.

### E. Beam search
Beam search expands partial builds, scores them, and retains only a fixed number (the beam width) at each stage.

Example:
1. Generate partial CPU choices.
2. Expand with compatible motherboards.
3. Score the partial builds.
4. Keep only the best N.
5. Add RAM and GPU, score again, and continue.

Beam search can be fast, but it is approximate. It may discard a partial build that would have become the best complete build later. Scoring partial builds carefully is important.

### F. Branch and bound
Branch and bound searches combinations while using bounds to eliminate branches that cannot beat the best known solution. It can find an optimal answer when the bounds and search are implemented correctly, but performance depends on the problem and quality of bounds.

### G. Constraint programming / CP-SAT
Google OR-Tools CP-SAT can model discrete choices and constraints, such as:
- Select exactly one CPU, motherboard, GPU, etc.
- Stay within a budget.
- Satisfy compatibility constraints.
- Maximize a benchmark-based objective.

It is a good advanced comparison, but not necessary for the first version.

## 8. Recommended development progression

Do not start with the most advanced optimizer. Build a correct, testable baseline first.

1. **Small catalog + exhaustive search:** learn combinations and establish correctness.
2. **Deterministic compatibility rules:** add tests for each rule.
3. **Early pruning/backtracking:** stop exploring invalid or over-budget branches.
4. **Benchmark-based scoring:** rank builds for a clearly defined use case.
5. **Branch and bound:** improve exact search where appropriate.
6. **CP-SAT or beam search:** compare advanced alternatives against the baseline.

Benchmark each approach on the same catalog and requirements. Measure:
- Runtime
- Number of partial and complete combinations explored
- Number of valid builds found
- Whether the best known solution is found
- Memory usage

Do not claim an optimizer is better just because it is more sophisticated. Show measurements.

## 9. Suggested architecture

A practical first architecture:

- **Frontend:** a web UI for browsing, building, and comparing PCs.
- **Backend:** Python API (e.g. FastAPI).
- **Database:** PostgreSQL for products, specifications, offers, and builds.
- **Compatibility module:** deterministic rules and validation reports.
- **Recommendation module:** candidate retrieval, search, constraints, scoring.
- **Data ingestion:** import and normalize retailer/manufacturer data.
- **Optional cache:** Redis later, if actual traffic or repeated expensive queries justify it.
- **Optional LLM layer:** natural-language requirements and grounded explanations.

Potential data entities:
- `Product`
- `ProductCategory`
- `ProductSpecification`
- `Retailer`
- `RetailerOffer`
- `Benchmark`
- `Build`
- `BuildItem`
- `CompatibilityRule` (or rules implemented in code, with data-driven thresholds where appropriate)

## 10. Important design principles

- Treat price and stock as time-sensitive observations; store when each was checked.
- Keep source provenance for specifications and retailer offers.
- Separate products from retailer offers.
- Model unknown data explicitly.
- Keep compatibility rules deterministic and unit-tested.
- Keep recommendation objectives explicit; “best PC” is meaningless without defining best for what.
- Do not use an LLM to guess prices, benchmark scores, or hardware specifications.
- Start with a small curated catalog and expand only after the data model and rules are reliable.

## 11. Prototype included

The companion `pc_builder_prototype.html` is a deliberately small, standalone browser prototype. It demonstrates:
- Selecting sample components
- Live total price
- Budget status
- Basic CPU/motherboard socket compatibility
- Basic motherboard/RAM generation compatibility
- A simple compatibility summary

It uses fictional illustrative prices and a tiny sample catalog. It is not connected to a backend, retailer feeds, or real Egyptian prices. It is a UI/logic sketch, not a production compatibility engine.
