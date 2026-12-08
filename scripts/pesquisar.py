import json, re, time, html
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen

QUERIES = [
 "PC gaming Ryzen 5 7600 32GB RX 9070 XT Portugal",
 "PC gaming RTX 5070 Ti 32GB Portugal",
 "PC gaming RX 9070 XT 32GB Espanha",
 "site:pccomponentes.pt PC gaming RTX 5070 32GB",
 "site:globaldata.pt computador gaming RX 9070 XT",
 "site:pcdiga.com computador gaming RTX 5070",
 "site:amazon.es PC gaming RTX 5070 Ti 32GB",
 "site:mediamarkt.es PC gaming RX 9070 XT",
]
HOSTS = ("amazon.", "pccomponentes", "pcdiga", "globaldata", "mediamarkt", "worten", "fnac", "new-market", "kuantokusta")
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; PromoPC4K/0.2)"}

def fetch(url):
    req = Request(url, headers=HEADERS)
    with urlopen(req, timeout=20) as r:
        return r.read().decode("utf-8", "replace")

def clean(s):
    return html.unescape(re.sub(r"<[^>]+>", " ", s)).strip()

def main():
    seen, offers, errors = set(), [], []
    for query in QUERIES:
        try:
            page = fetch("https://html.duckduckgo.com/html/?q=" + quote(query))
            blocks = re.findall(r'<div class="result[^"]*".*?</div>\s*</div>', page, re.S)
            for block in blocks:
                m = re.search(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
                if not m:
                    continue
                url = html.unescape(m.group(1)).split("#")[0]
                title = clean(m.group(2))
                host = urlparse(url).netloc.lower()
                if not url.startswith("http") or url in seen or not any(h in host for h in HOSTS):
                    continue
                seen.add(url)
                sm = re.search(r'class="result__snippet"[^>]*>(.*?)</', block, re.S)
                snippet = clean(sm.group(1)) if sm else ""
                offers.append({
                    "titulo": title, "loja_dominio": host, "url": url,
                    "preco_indicado_eur": None, "estado": "pista_nao_verificada",
                    "dentro_orcamento": None, "consulta": query,
                    "excerto": snippet,
                    "observacao": "Confirmar preço, vendedor, portes, especificações e stock na loja."
                })
            time.sleep(2)
        except Exception as e:
            errors.append({"consulta": query, "erro": str(e)[:250]})
    out = Path("dados/ofertas.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "versao": "0.2.0",
        "atualizado_utc": datetime.now(timezone.utc).isoformat(),
        "orcamento_maximo_eur": 1400,
        "nota": "Pistas de pesquisa, não preços confirmados.",
        "total_pistas": len(offers), "ofertas": offers, "erros": errors
    }
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"PromoPC 4K: {len(offers)} pistas; {len(errors)} consultas com erro.")
    print(f"Resultados: {out}")

if __name__ == "__main__":
    main()
