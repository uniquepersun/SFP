"""Supplier adapters: JLC/LCSC (unofficial endpoints), Mouser and DigiKey (API keys from env).

Env: MOUSER_API_KEY, DIGIKEY_CLIENT_ID, DIGIKEY_CLIENT_SECRET. Searches go through Cache.
"""
import os
import re
import time
from dataclasses import dataclass, field

import httpx

from .cache import Cache, part_key

UA = {"User-Agent": "Mozilla/5.0"}
SEARCH_TTL = 3600  # stock/price go stale quickly; datasheet URLs are stored alongside


@dataclass
class Part:
    supplier: str
    sku: str
    mpn: str
    manufacturer: str
    description: str
    stock: int
    prices: list[tuple[int, float]]  # (min qty, unit price USD), ascending
    datasheet: str = ""
    extra: dict = field(default_factory=dict)  # e.g. jlc library type: basic/expand

    def price_at(self, qty: int) -> float | None:
        best = None
        for q, p in self.prices:
            if qty >= q:
                best = p
        return best


def _num(s) -> float:
    m = re.search(r"[\d.]+", str(s).replace(",", ""))
    return float(m.group()) if m else 0.0


class Supplier:
    name = ""
    probe = "RP2040"

    def configured(self) -> bool:
        return True

    def _search(self, query: str, limit: int) -> list[Part]:
        raise NotImplementedError

    def search(self, query: str, cache: Cache, limit: int = 10, offline: bool = False) -> list[Part]:
        rows = cache.fetch(part_key(self.name, f"q:{query}:{limit}"), SEARCH_TTL,
                           lambda: [p.__dict__ for p in self._search(query, limit)], offline)
        return [Part(**r) for r in rows]

    def health(self) -> tuple[bool, str]:
        """Uncached probe. Returns (ok, detail)."""
        if not self.configured():
            return False, "not configured"
        t = time.time()
        try:
            n = len(self._search(self.probe, 1))
        except Exception as e:
            return False, f"{type(e).__name__}: {e}"[:160]
        return (n > 0, f"{n} result(s) in {time.time() - t:.1f}s" if n else "reachable but no results")


class JLC(Supplier):
    name = "jlc"
    URL = "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList"

    def _search(self, query, limit):
        r = httpx.post(self.URL, json={"keyword": query, "currentPage": 1, "pageSize": limit}, headers=UA, timeout=20)
        r.raise_for_status()
        j = r.json()
        if j.get("code") != 200:
            raise RuntimeError(f"jlc code {j.get('code')}: {j.get('message')}")
        return [Part("jlc", c["componentCode"], c["componentModelEn"], c.get("componentBrandEn") or "",
                     c.get("describe") or c.get("componentName") or "", c["stockCount"],
                     [(p["startNumber"], p["productPrice"]) for p in c["componentPrices"]],
                     c.get("dataManualUrl") or "",
                     {"library": c.get("componentLibraryType"), "package": c.get("componentSpecificationEn"),
                      "url": c.get("lcscGoodsUrl")})
                for c in ((j.get("data") or {}).get("componentPageInfo") or {}).get("list") or []]  # "no results" arrives as list: null


class LCSC(Supplier):
    """LCSC product detail by C-number (keyword search is JLC's job; LCSC prices are retail USD)."""
    name = "lcsc"
    probe = "C2040"
    URL = "https://wmsc.lcsc.com/ftps/wm/product/detail"

    def _search(self, query, limit):
        if not re.fullmatch(r"C\d+", query):
            return []
        r = httpx.get(self.URL, params={"productCode": query}, headers=UA, timeout=20)
        r.raise_for_status()
        j = r.json()
        if j.get("code") != 200 or not j.get("result"):
            raise RuntimeError(f"lcsc code {j.get('code')}: {j.get('msg')}")
        d = j["result"]
        return [Part("lcsc", d["productCode"], d["productModel"], d.get("brandNameEn") or "",
                     d.get("productIntroEn") or d.get("productNameEn") or "", d.get("stockNumber") or 0,
                     [(p["ladder"], float(p["usdPrice"])) for p in d.get("productPriceList", []) if "usdPrice" in p],
                     d.get("pdfUrl") or "", {"package": d.get("encapStandard")})]


class Mouser(Supplier):
    name = "mouser"
    URL = "https://api.mouser.com/api/v1/search/keyword"

    def configured(self):
        return bool(os.environ.get("MOUSER_API_KEY"))

    def _search(self, query, limit):
        r = httpx.post(self.URL, params={"apiKey": os.environ["MOUSER_API_KEY"]}, timeout=20,
                       json={"SearchByKeywordRequest": {"keyword": query, "records": limit, "startingRecord": 0}})
        r.raise_for_status()
        j = r.json()
        if j.get("Errors"):
            raise RuntimeError(str(j["Errors"])[:150])
        return [Part("mouser", p["MouserPartNumber"], p.get("ManufacturerPartNumber", ""), p.get("Manufacturer", ""),
                     p.get("Description", ""), int(_num(p.get("AvailabilityInStock") or p.get("Availability") or 0)),
                     [(int(b["Quantity"]), _num(b["Price"])) for b in p.get("PriceBreaks", [])],
                     p.get("DataSheetUrl") or "")
                for p in j["SearchResults"]["Parts"]]


class DigiKey(Supplier):
    name = "digikey"
    BASE = "https://api.digikey.com"
    _tok: tuple[str, float] = ("", 0.0)

    def configured(self):
        return bool(os.environ.get("DIGIKEY_CLIENT_ID") and os.environ.get("DIGIKEY_CLIENT_SECRET"))

    def _token(self) -> str:
        if time.time() < self._tok[1]:
            return self._tok[0]
        r = httpx.post(f"{self.BASE}/v1/oauth2/token", timeout=20, data={
            "client_id": os.environ["DIGIKEY_CLIENT_ID"], "client_secret": os.environ["DIGIKEY_CLIENT_SECRET"],
            "grant_type": "client_credentials"})
        r.raise_for_status()
        j = r.json()
        DigiKey._tok = (j["access_token"], time.time() + j.get("expires_in", 600) - 30)
        return j["access_token"]

    def _search(self, query, limit):
        r = httpx.post(f"{self.BASE}/products/v4/search/keyword", timeout=20, json={"Keywords": query, "Limit": limit},
                       headers={"Authorization": f"Bearer {self._token()}",
                                "X-DIGIKEY-Client-Id": os.environ["DIGIKEY_CLIENT_ID"]})
        r.raise_for_status()
        out = []
        for p in r.json().get("Products", []):
            v = (p.get("ProductVariations") or [{}])[0]
            out.append(Part("digikey", v.get("DigiKeyProductNumber", ""), p.get("ManufacturerProductNumber", ""),
                            (p.get("Manufacturer") or {}).get("Name", ""),
                            (p.get("Description") or {}).get("ProductDescription", ""), p.get("QuantityAvailable", 0),
                            [(s["BreakQuantity"], s["UnitPrice"]) for s in v.get("StandardPricing", [])],
                            p.get("DatasheetUrl") or ""))
        return out


ALL: list[Supplier] = [JLC(), LCSC(), Mouser(), DigiKey()]
