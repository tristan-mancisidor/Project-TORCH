# How we pick, tag and link claims

Torch is a short version of a larger private research archive named Prometheus. Information goes one way only, from Prometheus to Torch.

## How we pick

A claim goes in only if all of these are true:

1. It is a big finding in one of the [15 fields](fields.md).
2. It has a public link that anyone can try to open.
3. It is about public work, public records or a public figure's public words.

We leave out private people, private lives, and guesses about deaths or missing people.

## How we date

We use the source's own date, not the day we read it. An old record from before 2025 is listed on the day it became public. A record dated 2025 goes in the 2025 report, even if it became public in 2026.

## How we tag

- **Verified.** The official document, filing or published paper says it. For a public event, such as a signed deal, a named news report is enough.
- **Assessed.** Our own reasoning from the evidence. Someone else could reason in another way.
- **Observed.** Something that is in, or missing from, a source.
- **Claim only.** A person or company said it. There is no outside proof yet.

"Verified" means that the source says it. It does not mean that the source is right. A paper can be wrong, and some papers here are not yet peer reviewed.

## How we link

- Each claim has a number, such as `2026-14`. The same number is in the [source tables](sources/).
- We use our own words. We quote a sentence or two at most.
- When we use a news report because the original is hard to open, the link says so.
- The column `opened_by_us` in the source tables is `no` when we did not read the page at its public link. This is true for the war.gov links and for TAE's science papers and poster. For those we read saved copies of the documents. The link check confirms that the public links answer. Please tell us if a link fails or shows the wrong file.

## Checks

Two checks run on each change:

- `tools/privacy_scan.sh` looks for secrets and personal details in all files and all commits.
- `tools/check_links.py` checks that each claim has a tag and a working link that matches the source table.

A failed check blocks the change.

## Corrections

We do not hide mistakes. We fix the report and add a dated line to its Corrections part and to [CORRECTIONS.md](CORRECTIONS.md).
