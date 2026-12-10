#!/usr/bin/env python3
"""Проверка выпуска каталога перед публикацией (и после — с --remote).

Сверяет catalog.db и catalog.json с catalog-manifest.json: размер, SHA-256, целостность SQLite,
число позиций и фото, номер версии внутри JSON. Выпуск №28 ушёл с обрезанной базой
(786 444 байт вместо 1 527 808) — телефоны её отбраковали; эта проверка ловит такое до публикации.

  python3 check-release.py            # файлы в этой папке
  python3 check-release.py --remote   # то, что отдают адреса из манифеста (после публикации)
"""
import hashlib
import json
import sqlite3
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "AE69Catalog-check", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=60) as res:
        return res.read()


def main() -> int:
    remote = "--remote" in sys.argv
    m = json.loads((ROOT / "catalog-manifest.json").read_text(encoding="utf-8"))
    db = fetch(m["url"]) if remote else (ROOT / "catalog.db").read_bytes()
    js = fetch(m["jsonUrl"]) if remote else (ROOT / "catalog.json").read_bytes()
    problems = []
    if len(db) != m["size"]:
        problems.append(f"catalog.db: {len(db)} байт, в манифесте {m['size']}")
    if hashlib.sha256(db).hexdigest() != m["sha256"]:
        problems.append("catalog.db: SHA-256 не совпадает с манифестом")
    with tempfile.NamedTemporaryFile(suffix=".db") as tmp:
        tmp.write(db)
        tmp.flush()
        try:
            con = sqlite3.connect(f"file:{tmp.name}?mode=ro", uri=True)
            check = con.execute("PRAGMA integrity_check").fetchone()[0]
            products = con.execute("SELECT COUNT(*) FROM products").fetchone()[0]
            photos = con.execute("SELECT COUNT(*) FROM photos").fetchone()[0]
            con.close()
            if check != "ok":
                problems.append(f"catalog.db: integrity_check = {check}")
            if products != m["productCount"] or products < m.get("minProductCount", 1000):
                problems.append(f"catalog.db: позиций {products}, в манифесте {m['productCount']}")
            if photos != m.get("photoCount", photos):
                problems.append(f"catalog.db: фото {photos}, в манифесте {m['photoCount']}")
        except sqlite3.DatabaseError as e:
            problems.append(f"catalog.db не открывается: {e}")
    if "jsonSha256" in m:
        if len(js) != m.get("jsonSize", len(js)):
            problems.append(f"catalog.json: {len(js)} байт, в манифесте {m['jsonSize']}")
        if hashlib.sha256(js).hexdigest() != m["jsonSha256"]:
            problems.append("catalog.json: SHA-256 не совпадает с манифестом")
    payload = json.loads(js)
    if payload.get("dataVersion") != m["dataVersion"]:
        problems.append(f"catalog.json: версия {payload.get('dataVersion')}, в манифесте {m['dataVersion']}")
    if len(payload.get("products", [])) != m["productCount"]:
        problems.append(f"catalog.json: позиций {len(payload.get('products', []))}, в манифесте {m['productCount']}")
    where = "адреса манифеста" if remote else "файлы папки"
    if problems:
        print(f"Выпуск №{m['dataVersion']} ({where}) НЕ готов:")
        for p in problems:
            print(" -", p)
        return 1
    print(f"Выпуск №{m['dataVersion']} ({where}): ок — {m['productCount']} позиций, {m.get('photoCount')} фото, "
          f"база {m['size']} байт, SHA-256 совпадает, integrity_check ok, JSON №{payload['dataVersion']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
