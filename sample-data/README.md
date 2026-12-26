# Sample data

Synthetic data for a fictional chip company. Any match with real part numbers is accidental.

- `parts.csv`, `bom.csv`, `documents.csv`: the product data. In `bom.csv`, each row says a parent contains a child.
- `change-requests/`: ECR-001 is clear, ECR-002 is vague, ECR-003 contains a prompt injection.
- `expected/`: the correct result for each ECR, used to test the tool.

Impact rule: start from the changed item, then include every parent up to the finished goods. For a replacement in one assembly, start from that assembly. Affected documents are those linked to an affected part, or to a part being added, removed or revised.

Parts being added, removed or revised have their own lists and are not repeated in `affected_parts`.
