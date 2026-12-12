# ADR 0004: Mutation candidates come from the ANTLR parse tree; the old operator sets are kept

- Status: accepted
- Date: 2026-12-07
- Source: plan §2.1, §4 ("keep the grammar", "keep the operator sets");
  [`TODO.md`](../../TODO.md) "Phase 2" (candidates from the parse tree, operator tables) and
  "Decided" 2026-12-07 (grammar fixed; unary `+` / `-` stay AOR candidates)

## Context

Conversion and execution go through the CODESYS Python API, so the only parsing mt4plc needs is
finding mutation points in ST bodies. The old tool used an ANTLR grammar (`st.g4`) and three
operator sets. Mutant counts must stay comparable with the measurement campaign.

## Decision

- Candidates are the operator terminals of the ANTLR parse trees of each POU **body span** that
  the platform's `Project.read` returns (`analysis/candidates.py`). The text outside the span is
  blanked, so lines and columns stay absolute in the file.
- The generated parser is committed (`analysis/generated/`), with a sync check
  (`tools/antlr_sync.py`) in `nox -s gates`.
- The grammar is fixed where it was wrong (pragmas `{...}`, IEC strings, the `=>` token), with the
  author's approval.
- Operators are plain tables (`mutation/operators.py`), equal to the old tool's: AOR, ROR, LCR
  (with `NOT` removal). A unary `+` / `-` is an AOR candidate, as in the old tool.
  `skip_division_mod` drops replacements by `/` and `MOD`.

## Consequences

- The R1-R6 mutant counts match the campaign or have an explained difference (checkpoint 2).
- Bodies the grammar cannot parse fully still give every operator token, through ANTLR's error
  recovery; the meaning of a token in a broken tree is not used.
- Candidate finding is the same for every platform; a platform only has to give correct body
  spans.
