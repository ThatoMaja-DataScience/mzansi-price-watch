# ADR 0004: Responsible collection

**Status:** accepted

## Context
Takealot has no public product-data API for shoppers. Its website loads search results from a
JSON endpoint (`api.takealot.com/rest/v-1-12-0/searches/products`), which this project reads.
Collecting data from someone else's site comes with obligations.

## Decision
- **Low volume:** about 20 terms × up to 3 pages = 60 requests a day, sequential, with a
  1.5-second delay between pages and exponential back-off on 429 or 5xx responses.
- **Transparent:** a descriptive User-Agent that says what the client is.
- **No personal data:** product listings only. No reviews text, no seller or user details.
- **Non-commercial:** a personal portfolio and learning project. Data is not resold or republished in bulk.
- **Fail loudly on change:** if the response shape changes, the extractor raises
  `SchemaChangedError` instead of quietly writing bad data.

## Consequences
The dataset is small: a basket of about 2,000 listings, not the whole catalogue. That's
enough to show the engineering and the insight. If Takealot asks for collection to stop,
or its terms prohibit it, the connector should be switched off. The pipeline works the same
with any other source.
