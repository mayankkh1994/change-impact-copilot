# Request: Impact engine

As a change analyst, I want to say which parts a change touches and get back everything it affects, so that nothing is missed in my impact assessment.

- It works on the product data I have already imported (feature 001).
- I describe the change with part numbers: what is replaced, added, removed or revised, and in which assembly if it applies to only one. Reading this from the text of a change request comes later, in feature 003.
- Show every affected part, with the BOM path that explains why it is affected.
- Show every affected document, and which part it belongs to.
- Tell me clearly if something in my input is wrong, such as a part that doesn't exist or isn't used in that assembly.
- The same input on the same data must always give the same answer. No AI decides what is affected.
- I can run it from the command line, and later features can reuse the result.
- It should stay quick on the largest data the import accepts.

The results must match `sample-data/expected/` for ECR-001 and ECR-003. ECR-002 is too vague to describe with part numbers, so it belongs to feature 003.

## To confirm with me
The impact rule in `sample-data/README.md` is a first draft that I have not confirmed. Before the spec is ready, ask me whether it is right, for example:
- Should it always go all the way up to the finished goods?
- Should documents of parts below the changed item be included?
- Do lifecycle states, such as obsolete, change what is reported?

## Also in this feature
Add short instructions to the main `README.md` for installing the tool, importing data and running an impact check.
