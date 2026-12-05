"""Write synthetic X12 850 samples and a sample map. Output is deterministic."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

ORDERS = [  # one dict per sample file
    {"file": "po_1001.edi", "ctrl": 101, "po": "PO-1001", "dept": "DEPT-10", "ven": "VEND-77",
     "items": [("10", "EA", "5.00"), ("4", "EA", "12.50")], "sep": "*", "csep": ">",
     "nl": "\n"},
    {"file": "po_1002.edi", "ctrl": 102, "po": "PO-1002", "dept": "DEPT-20", "ven": "VEND-77",
     "items": [("2", "CA", "30.00"), ("8", "EA", "1.25"), ("1", "BX", "9.99")],
     "sep": "*", "csep": ">", "nl": ""},
    {"file": "po_1003.edi", "ctrl": 103, "po": "PO-1003", "dept": "DEPT-10", "ven": "VEND-78",
     "items": [("6", "EA", "7.00")], "sep": "|", "csep": "^", "nl": "\n"},
]

MAP = {
    "schema": "edimapdoc-map/1", "set": "850", "title": "Purchase order inbound (demo)",
    "qualify": {"N1": "N101", "REF": "REF01"},
    "segments": {
        "BEG": {"name": "Order header", "elements": {
            "BEG01": {"name": "Header code A", "target": "order.purpose", "rule": "constant 00"},
            "BEG02": {"name": "Header code B", "target": "order.type", "rule": "copy"},
            "BEG03": {"name": "PO number", "target": "order.po_number", "rule": "copy"},
            "BEG05": {"name": "PO date", "target": "order.date", "rule": "CCYYMMDD to ISO date"}}},
        "REF[DP]": {"name": "Department", "elements": {
            "REF01": {"name": "Reference type", "rule": "selects this segment"},
            "REF02": {"name": "Department", "target": "order.department", "rule": "copy"}}},
        "REF[IA]": {"name": "Vendor number", "elements": {
            "REF01": {"name": "Reference type", "rule": "selects this segment"},
            "REF02": {"name": "Vendor number", "target": "order.vendor_id", "rule": "copy"}}},
        "FOB": {"name": "Terms", "elements": {
            "FOB01": {"name": "Terms code", "target": "order.terms", "rule": "copy"}}},
        "DTM": {"name": "Date", "elements": {
            "DTM01": {"name": "Date type", "target": "order.date_type", "rule": "copy"},
            "DTM02": {"name": "Date", "target": "order.ship_date", "rule": "CCYYMMDD to ISO date"}}},
        "N1[ST]": {"name": "Ship-to", "elements": {
            "N101": {"name": "Party code", "rule": "selects this segment"},
            "N102": {"name": "Name", "target": "order.ship_to.name", "rule": "copy"},
            "N103": {"name": "ID type", "target": "order.ship_to.id_type", "rule": "copy"},
            "N104": {"name": "ID", "target": "order.ship_to.id", "rule": "copy"}}},
        "N1[BT]": {"name": "Bill-to", "elements": {
            "N102": {"name": "Name", "target": "order.bill_to.name", "rule": "copy"}}},
        "N3": {"name": "Ship-to street", "elements": {
            "N301": {"name": "Street", "target": "order.ship_to.street", "rule": "copy"}}},
        "N4": {"name": "Ship-to city", "elements": {
            "N401": {"name": "City", "target": "order.ship_to.city", "rule": "copy"},
            "N402": {"name": "Region", "target": "order.ship_to.region", "rule": "copy"},
            "N403": {"name": "Postal code", "target": "order.ship_to.postal", "rule": "copy"}}},
        "PO1": {"name": "Order line", "elements": {
            "PO101": {"name": "Line number", "target": "line.number", "rule": "copy"},
            "PO102": {"name": "Quantity", "target": "line.quantity", "rule": "copy"},
            "PO103": {"name": "Unit", "target": "line.unit", "rule": "copy"},
            "PO104": {"name": "Unit price", "target": "line.unit_price", "rule": "copy"}}},
        "PID": {"name": "Line text", "elements": {
            "PID01": {"name": "Text type", "target": "line.text_type", "rule": "copy"},
            "PID05": {"name": "Description", "target": "line.description", "rule": "copy"}}},
        "CTT": {"name": "Totals", "elements": {
            "CTT01": {"name": "Line count", "target": "order.line_count", "rule": "check only"}}},
    },
    "ignore": ["ISA*", "GS*", "ST*", "SE*", "GE*", "IEA*", "CTT02"],
}


def build_edi(o, se01=None, envelope=True):
    """Return the text of one synthetic interchange."""
    s, c, t, nl = o["sep"], o["csep"], o["ctrl"], o["nl"]
    body = [["ST", "850", "0001"],
            ["BEG", "00", "SA", o["po"], "", "20260301"],
            ["REF", "DP", o["dept"]],
            ["REF", "IA", o["ven"]],
            ["FOB", "PP"],
            ["DTM", "002"],
            ["N1", "ST", "Acme Distribution", "92", f"DEMO-ST-{t - 100}"],
            ["N3", "100 Example St"],
            ["N4", "Sampletown", "ZZ", "00000"],
            ["PER", "BD", "Demo Buyer", "TE", "5550100"]]
    for n, (qty, unit, price) in enumerate(o["items"], 1):
        body.append(["PO1", str(n), qty, unit, price, "", "BP", f"DEMO-ITEM-{n}"])
        body.append(["PID", "F", "", "", "", f"Demo item {n}"])
    body.append(["CTT", str(len(o["items"])), "0"])
    count = len(body) + 1
    body.append(["SE", se01 or str(count), "0001"])
    isa13 = f"{t:09d}"
    head = [["ISA", "00", " " * 10, "00", " " * 10, "ZZ", "DEMOSENDER".ljust(15), "ZZ",
             "DEMORECEIVER".ljust(15), "260301", "1200", "U", "00401", isa13, "0", "T", c],
            ["GS", "PO", "DEMOSENDER", "DEMORECEIVER", "20260301", "1200", str(t), "X",
             "004010"]]
    tail = [["GE", "1", str(t)], ["IEA", "1", isa13]]
    segs = (head if envelope else head[1:2]) + body + (tail if envelope else tail[:1])
    return "".join(s.join(seg) + "~" + nl for seg in segs)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def main(root=None):
    """Write all sample files under root. Return the list of paths."""
    root = Path(root) if root else ROOT
    out = []
    for o in ORDERS:
        out.append(root / "samples" / "850" / o["file"])
        write(out[-1], build_edi(o))
    out.append(root / "samples" / "map_850.json")
    write(out[-1], json.dumps(MAP, indent=2) + "\n")
    # bad sample 1: no ISA segment
    out.append(root / "samples" / "bad" / "no_isa.edi")
    write(out[-1], build_edi(ORDERS[0], envelope=False))
    # bad sample 2: SE01 says 3 segments fewer than the real count
    out.append(root / "samples" / "bad" / "se_count.edi")
    real = build_edi(ORDERS[0]).count("~") - 4
    write(out[-1], build_edi(ORDERS[0], se01=str(real - 3)))
    return out


if __name__ == "__main__":
    for p in main():
        print(f"wrote {p.relative_to(ROOT).as_posix()}")
    sys.exit(0)
