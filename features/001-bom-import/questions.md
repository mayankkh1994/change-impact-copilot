# Questions: BOM import

Reply "recommended" to accept a suggestion.

## Q1: When you load a newer version of the files, should it replace the old data completely, and should the old version be kept?
Why it matters: It decides how the data is stored. If old versions are not kept, you cannot later show which BOM an earlier impact assessment was based on. If new files were merged into the old data instead, parts you had removed would stay in the BOM.
Recommended: Each load is a complete new version, and impact analysis uses the latest. Older versions are kept unchanged and can be listed. Comparing versions can come later.
Answer: "Accept all" (owner, 2026-12-26): the recommended answer is accepted.

## Q2: Can the parts file contain more than one revision of the same part, for example PK-6001 at both B and C?
Why it matters: The BOM file links part numbers without revisions. With two revisions of a part, the tool could not tell which one an assembly uses, so the BOM file would need extra columns.
Recommended: No. Each part number appears once, at its current revision, and a second row is reported as a mistake.
Answer: "Accept all" (owner, 2026-12-26): the recommended answer is accepted.

## Q3: Can one document cover several parts, for example one qualification report for two products?
Why it matters: The sample files show one part per document. If a document can cover more and the tool does not support it, affected documents will be missed.
Recommended: Yes. Repeat the document on one row per part, with the same title, type and revision on each row. The file columns stay as they are.
Answer: "Accept all" (owner, 2026-12-26): the recommended answer is accepted.

## Q4: Is a command you run in a terminal enough for this feature, with the web upload following in feature 005?
Why it matters: It decides what you can use when this feature is finished. A web upload now also means building page, upload and browser security work that the backlog places later.
Recommended: Yes, a terminal command now. The import code is written so the web page can reuse it.
Answer: "Accept all" (owner, 2026-12-26): the recommended answer is accepted.

## Q5: How large are your realistic files, and how long may an import take?
Why it matters: "Realistic" needs a number to test against. Larger files are refused, so a limit that is too low would block you. Please give rough sizes only, not real data.
Recommended: Up to 100,000 parts, 500,000 BOM rows and 100,000 document rows, at most 50 MB per file, imported within 60 seconds on your laptop.
Answer: "Accept all" (owner, 2026-12-26): the recommended answer is accepted.

## Assumptions confirmed by the owner
The owner was also asked about these two, and replied "Accept all" (2026-12-26):
- The same parent and child on two BOM rows is an error.
- A document without a part is an error.
