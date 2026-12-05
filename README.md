# edi-map-doc-generator

[![ci](https://github.com/andrew-myers-collab/edi-map-doc-generator/actions/workflows/ci.yml/badge.svg)](https://github.com/andrew-myers-collab/edi-map-doc-generator/actions/workflows/ci.yml)

An EDI map often lives only inside a translator, so partners and new team members cannot see which X12 element goes to which business field. This tool reads X12 sample files and a JSON map file. It writes a mapping specification (Markdown and HTML) with segment and element usage, sample values, target fields, and a list of unmapped or unused elements. Python 3, standard library only.

## Quick start

```
python tools/gen_samples.py
python -m edimapdoc doc samples/850 --map samples/map_850.json --out out
python -m edimapdoc gaps samples/850 --map samples/map_850.json
python -m edimapdoc usage samples/850
python -m unittest discover -s tests -t .
```

Commands:

- `doc SAMPLES... --map MAP.json --out DIR [--title TEXT] [--mask]` writes `DIR/mapping.md` and `DIR/mapping.html`. Exit 0 = no error finding, 1 = an error finding, 2 = input error (MAP090).
- `gaps SAMPLES... --map MAP.json [--format text|json]` prints findings only. Same exit codes.
- `usage SAMPLES... [--set 850] [--qualify N1:N101,REF:REF01] [--format text|json]` profiles samples with no map.

SAMPLES are files or folders (`*.edi`, `*.x12`, `*.txt`, sorted by name). `--mask` replaces each sample letter with `X` and each digit with `9`, and keeps the length, so you can share the output.

## Map file format

```json
{"schema": "edimapdoc-map/1", "set": "850", "title": "Purchase order inbound",
 "qualify": {"N1": "N101", "REF": "REF01"},
 "segments": {
   "BEG": {"name": "Order header", "elements": {
     "BEG03": {"name": "PO number", "target": "order.po_number", "rule": "copy"}}},
   "N1[ST]": {"name": "Ship-to", "elements": {
     "N102": {"name": "Name", "target": "order.ship_to.name"}}}},
 "ignore": ["ISA*", "GS*", "ST*", "SE*", "GE*", "IEA*", "CTT02"]}
```

Keys:

- `schema` (required): must be `edimapdoc-map/1`.
- `set` (required): the transaction set id (ST01) that the map describes.
- `title`: page title. `--title` overrides it.
- `qualify`: segment tag to the element that selects the segment, for example `"N1": "N101"`.
- `segments`: segment key to `{name, elements}`. A segment key is `TAG` or `TAG[qualifier]`.
- `elements`: element key (`PO103`) or component key (`PO103-1`) to `{name, target, rule, shared}`. `name`, `target` and `rule` are text. `shared: true` lets two elements use the same target.
- `ignore`: element keys, matched exactly or by prefix when the entry ends with `*`. An entry also hides a segment when it equals the segment key or is a prefix of it.

## What the reader takes from ISA

- The element separator is the character at index 3.
- ISA has 16 elements. The component separator is ISA16.
- The segment terminator is the character after ISA16. A CR or LF after a terminator is skipped.
- A leading BOM or white space is skipped.
- ISA must be 106 characters (the fixed-width layout), else MAP090.

## Findings

| Code | Severity | Meaning |
| --- | --- | --- |
| MAP001 | warning | Element has a value in the samples, is not in the map, not ignored, and its segment is in the map |
| MAP002 | warning | Mapped element never has a value in any sample |
| MAP003 | warning | Segment in the samples has no map entry and is not ignored (one finding per segment) |
| MAP004 | info | Map segment never seen in the samples |
| MAP005 | error | No transaction set in the samples matches the map `set` |
| MAP006 | error | Two map elements share a `target` (unless both have `shared: true`) |
| MAP007 | info | Element has more than one distinct value and its rule text holds `constant` |
| MAP010 | error | SE01 differs from the real segment count (ST to SE inclusive) |
| MAP011 | error | ST02 differs from SE02, GS06 from GE02, or ISA13 from IEA02 |
| MAP012 | warning | GE01 or IEA01 count differs |
| MAP090 | input error | No ISA, bad ISA length, bad tag, bad map JSON or schema, unreadable file (exit 2) |

Text line format: `MAP001 warning  PO1/PO106  present in 3 of 3 samples, not mapped`.

## Sample output

`python -m edimapdoc doc samples/850 --map samples/map_850.json --out out` prints:

```
read 3 files, 3 transaction sets (850), 14 segment keys
MAP001 warning  PO1/PO106  present in 3 of 3 samples, not mapped
MAP001 warning  PO1/PO107  present in 3 of 3 samples, not mapped
MAP002 warning  DTM/DTM02  mapped, no value in any of 3 samples
MAP003 warning  PER  segment in 3 of 3 samples, not in map
MAP004 info     N1[BT]  map segment not in any of 3 samples
wrote out/mapping.md, out/mapping.html
findings: 0 error, 4 warning, 1 info
```

An excerpt of `out/mapping.md`:

```
## PO1 - Order line

| Element | Name | Target | Rule | Used in | Max length | Sample values |
| --- | --- | --- | --- | --- | --- | --- |
| PO101 | Line number | line.number | copy | 3 of 3 | 1 | 1, 2, 3 |
| PO102 | Quantity | line.quantity | copy | 3 of 3 | 2 | 10, 4, 2 |
| PO103 | Unit | line.unit | copy | 3 of 3 | 2 | EA, CA, BX |
| PO104 | Unit price | line.unit_price | copy | 3 of 3 | 5 | 5.00, 12.50, 30.00 |
| PO106 | (not mapped) |  |  | 3 of 3 | 2 | BP |
| PO107 | (not mapped) |  |  | 3 of 3 | 11 | DEMO-ITEM-1, DEMO-ITEM-2, DEMO-ITEM-3 |
```

## Design notes

- Element names come only from your map file. The project ships no X12 dictionary, so it cannot name an element you did not name.
- Segment keys can carry a qualifier (`N1[ST]`, `REF[DP]`). One tag such as N1 or REF holds different business data by qualifier, and one map entry per tag would mix them.
- Output is deterministic: no date, `\n` line ends, same bytes on every run.
- The HTML page is one file with inline CSS, no script, and every text escaped. Unmapped rows have class `unmapped`.
- `samples_with` counts files with a non-empty value. `occurrences` counts values. A profile keeps up to 3 distinct values per element in first-seen order.
- The three sample files use different delimiters and line ends. `po_1003.edi` uses `|` and `^` to show that the reader takes delimiters from ISA.

## Limits

- No validation against an implementation guide, the X12 standard, or a partner rule set.
- No code lists, element types or loop rules. No HL loop trees. No EDIFACT.
- Sample values show only what the samples hold.
- The tool does not run or translate a map, and it never changes an X12 file.
- ISA must use the fixed 106-character layout.

All data is synthetic. X12 is a standard of the Accredited Standards Committee X12; this project ships no X12 dictionary text.
