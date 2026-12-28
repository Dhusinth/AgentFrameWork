"""Shared deterministic mock backend for ADK and Pydantic AI testing.

Install: pip install fastapi uvicorn
Run:     uvicorn mock_erp_api:app --host 127.0.0.1 --port 8009
Docs:    http://127.0.0.1:8009/docs

All data are fictional. State is in memory and resets when process restarts.
This is not a production ERP, authentication system, or vector search service.
"""
from decimal import Decimal
from threading import Lock
from typing import Literal
import hashlib
import json
import re

from fastapi import FastAPI, Header, HTTPException, Query
from pydantic import BaseModel, Field

app = FastAPI(title="ArkaFlows Shared Mock ERP API", version="1.0.0")
CURRENCY = "INR"
# sku, name, category, unit price, stock, vendor
CATALOG = [
    ("IT001", "Business Laptop 14 inch", "IT", 55000, 30, "V001"),
    ("IT002", "Desktop Computer", "IT", 42000, 18, "V001"),
    ("IT003", "24 inch LED Monitor", "IT", 10500, 45, "V001"),
    ("IT004", "Wireless Keyboard", "IT", 1200, 100, "V001"),
    ("IT005", "Wireless Mouse", "IT", 650, 120, "V001"),
    ("IT006", "USB-C Docking Station", "IT", 4900, 20, "V001"),
    ("IT007", "Network Switch 24 Port", "Networking", 11500, 15, "V002"),
    ("IT008", "Wi-Fi Access Point", "Networking", 7300, 12, "V002"),
    ("IT009", "CAT6 Ethernet Cable 5m", "Networking", 300, 200, "V002"),
    ("OF001", "Ergonomic Office Chair", "Furniture", 8500, 25, "V003"),
    ("OF002", "Office Desk", "Furniture", 12500, 10, "V003"),
    ("OF003", "A4 Printer Paper 500 Sheets", "Stationery", 280, 300, "V004"),
    ("OF004", "Black Toner Cartridge", "Stationery", 3200, 30, "V004"),
    ("OF005", "Document Folder Pack", "Stationery", 190, 150, "V004"),
    ("IT010", "UPS 1000VA", "IT", 5900, 8, "V001"),
]
PRODUCTS = {sku: dict(product_id=sku, name=name, category=category,
                      unit_price=price, currency=CURRENCY, unit="EA",
                      stock=stock, vendor_id=vendor, is_active=True)
            for sku, name, category, price, stock, vendor in CATALOG}
VENDORS = {
    vid: dict(vendor_id=vid, name=name, is_active=active, payment_terms="NET30")
    for vid, name, active in [
        ("V001", "Mock Tech Supplies", True),
        ("V002", "Mock Network Solutions", True),
        ("V003", "Mock Office Furniture", True),
        ("V004", "Mock Stationery Supply", True),
        ("V005", "Mock Legacy Supplier", False),
    ]
}
DOCS = [
    {"document_id":"KB001","title":"Purchase Order Process","content":"Authorised users can create purchase orders. Confirm the PO draft before ERP submission. ERP handles approval and vendor dispatch."},
    {"document_id":"KB002","title":"Vendor Validation","content":"Only existing active vendors are eligible for purchase orders. Vendor onboarding is not supported."},
    {"document_id":"KB003","title":"IT Asset Catalogue","content":"Business laptops, monitors, keyboards, mice and docking stations are available through the IT product catalogue."},
    {"document_id":"KB004","title":"Quotation Requirements","content":"Supplier quotations should include vendor, item descriptions, quantity, unit price and currency. Missing fields must be collected before confirmation."},
    {"document_id":"KB005","title":"Purchase Order Status","content":"New purchase orders are created in pending_approval status. The ERP returns a purchase order number."},
]
POS = {}
KEYS = {}
LOCK = Lock()

def matches(record, q):
    return not q or q.casefold() in " ".join(str(v) for v in record.values()).casefold()

def get_product(product_id):
    item = PRODUCTS.get(product_id)
    if item is None:
        raise HTTPException(404, "Product not found")
    return item

def get_vendor(vendor_id):
    vendor = VENDORS.get(vendor_id)
    if vendor is None:
        raise HTTPException(404, "Vendor not found")
    return vendor

def money(value):
    return float(Decimal(value).quantize(Decimal("0.01")))

@app.get("/health")
def health():
    return {"status":"ok", "mode":"mock"}

@app.get("/products")
def products(q: str = "", category: str = "", vendor_id: str = "",
             limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
    rows = [p for p in PRODUCTS.values() if matches(p, q)
            and (not category or p["category"].casefold() == category.casefold())
            and (not vendor_id or p["vendor_id"] == vendor_id)]
    return {"total":len(rows), "items":rows[offset:offset+limit]}

@app.get("/products/{product_id}")
def product(product_id: str):
    return get_product(product_id)

@app.get("/vendors")
def vendors(q: str = "", active: bool | None = None):
    rows = [v for v in VENDORS.values() if matches(v, q)
            and (active is None or v["is_active"] == active)]
    return {"total":len(rows), "items":rows}

@app.get("/vendors/{vendor_id}")
def vendor(vendor_id: str):
    return get_vendor(vendor_id)

@app.get("/pricing/{product_id}")
def pricing(product_id: str):
    p = get_product(product_id)
    return {k:p[k] for k in ("product_id","vendor_id","unit_price","currency","unit")}

@app.get("/competitor-prices/{product_id}")
def competitor_prices(product_id: str, limit: int = Query(3, ge=1, le=3)):
    p = get_product(product_id)
    if product_id == "OF005":
        return {"product_id": product_id, "items": [], "mock": True}
    result = [
        {"supplier": f"Mock Market Supplier {i}", "unit_price": money(Decimal(p["unit_price"])*factor),
         "currency": CURRENCY, "source_url": f"https://supplier{i}.example/{product_id}",
         "indicative":True}
        for i,factor in enumerate([Decimal("0.95"),Decimal("1.02"),Decimal("1.08")],1)
    ]
    return {"product_id":product_id, "items":result[:limit], "mock":True}

@app.get("/quotations/{quotation_id}")
def quotation(quotation_id: Literal["Q001","Q002","Q003"]):
    """Fixture representing extracted quotation JSON, not a real document parser."""
    fixtures = {
        "Q001":{"vendor_id":"V001","currency":CURRENCY,"items":[
            {"description":"Business Laptop 14 inch","quantity":2,"unit_price":54000},
            {"description":"24 inch LED Monitor","quantity":2,"unit_price":10000}]},
        "Q002":{"vendor_id":"V004","currency":CURRENCY,"items":[
            {"description":"A4 Printer Paper 500 Sheets","quantity":10,"unit_price":None}]},
        "Q003":{"vendor_id":"V005","currency":CURRENCY,"items":[
            {"description":"Unknown legacy item","quantity":1,"unit_price":1000}]},
    }
    return {"quotation_id":quotation_id, **fixtures[quotation_id]}

class SearchRequest(BaseModel):
    query: str = Field(min_length=1)
    top_k: int = Field(3, ge=1, le=5)

@app.post("/knowledge/search")
def knowledge_search(req: SearchRequest):
    """Deterministic keyword retrieval fixture for the RAG tool, not vector search."""
    tokens = set(re.findall(r"\b\w+\b", req.query.lower())) - {
        "a","an","the","is","are","how","what","can","i","to","of","in","do","my","and"}
    results = []
    for doc in DOCS:
        words = set(re.findall(r"\b\w+\b", (doc["title"]+" "+doc["content"]).lower()))
        score = len(tokens & words)
        if score:
            results.append({**doc,"score":score,"source":f"mock-kb://{doc['document_id']}"})
    results.sort(key=lambda x: (-x["score"], x["document_id"]))
    return {"query":req.query,"items":results[:req.top_k],"retrieval":"mock_keyword"}

class POLine(BaseModel):
    product_id: str
    quantity: int = Field(gt=0)
    unit_price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)

class PORequest(BaseModel):
    vendor_id: str
    currency: Literal["INR"] = "INR"
    cost_centre: str = Field(min_length=1)
    items: list[POLine] = Field(min_length=1)
    confirmed: bool = False

@app.post("/purchase-orders", status_code=201)
def create_po(req: PORequest, idempotency_key: str = Header(min_length=1)):
    # Mock validates explicit confirmation flag; production must verify an authenticated
    # confirmation recorded against the exact draft, not trust an agent-provided flag.
    if not req.confirmed:
        raise HTTPException(400,"Explicit user confirmation required")
    fingerprint = hashlib.sha256(json.dumps(req.model_dump(mode="json"),
                                    sort_keys=True).encode()).hexdigest()
    with LOCK:
        if idempotency_key in KEYS:
            old_hash, po_id = KEYS[idempotency_key]
            if old_hash != fingerprint:
                raise HTTPException(409,"Idempotency key already used with different data")
            return {**POS[po_id],"idempotent_replay":True}
        v = get_vendor(req.vendor_id)
        if not v["is_active"]:
            raise HTTPException(422,"Vendor inactive")
        lines, total = [], Decimal(0)
        for line in req.items:
            p = get_product(line.product_id)
            if not p["is_active"] or p["vendor_id"] != req.vendor_id:
                raise HTTPException(422, f"Product {line.product_id} not available for this vendor")
            subtotal = line.quantity * line.unit_price
            total += subtotal
            lines.append({"product_id":line.product_id,"name":p["name"],
                          "quantity":line.quantity,"unit_price":money(line.unit_price),
                          "line_total":money(subtotal)})
        po_id = f"PO-{len(POS)+1:05d}"
        po = {"po_number":po_id,"status":"pending_approval","vendor_id":req.vendor_id,
              "currency":req.currency,"cost_centre":req.cost_centre,"items":lines,
              "total":money(total)}
        POS[po_id] = po
        KEYS[idempotency_key] = (fingerprint, po_id)
        return {**po,"idempotent_replay":False}

@app.get("/purchase-orders")
def list_pos():
    with LOCK:
        return {"total":len(POS), "items":list(POS.values())}

@app.get("/purchase-orders/{po_number}")
def po_details(po_number: str):
    with LOCK:
        if po_number not in POS:
            raise HTTPException(404,"Purchase order not found")
        return POS[po_number]

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8009)
