#!/usr/bin/env python3
# PromoPC 4K - pesquisa direta de PCs gaming em lojas portuguesas
# Versao 0.6.0
#
# Usa Bing Web RSS (nao Google News) para descobrir paginas de produto.
# So considera paginas em dominios de lojas portuguesas autorizadas.
# Preco so e confirmado a partir de dados de produto/oferta da propria pagina.
# Sem preco confirmado, o item fica como pista e nao como promocao.

import base64
import html
import json
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

VERSION = "0.6.0"
MAX_PRICE = 1400.0
MAX_AGE_DAYS = 21
MAX_PAGES = 55
OUTPUT = Path("dados/ofertas.json")
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36 PromoPC4K/0.6"

# Apenas lojas com presenca/domínio português. Sem Amazon.es nem lojas espanholas.
STORE_HOSTS = (
    "globaldata.pt", "pcdiga.com", "worten.pt", "fnac.pt",
    "mediamarkt.pt", "kuantokusta.pt", "amazon.pt", "chip7.pt",
    "switchtechnology.pt", "insomnia.pt", "impulso.pt", "pccomponentes.pt"
)

# Pesquisas web normais, dirigidas a páginas de produto/compra, não a notícias.
QUERIES = []
for host in STORE_HOSTS:
    QUERIES.extend([
        f'site:{host} (PC gaming OR computador gaming OR desktop gaming) (RTX 5070 OR RTX 5070 Ti OR RX 9070 XT)',
        f'site:{host} (PC gaming OR computador gaming OR desktop gaming) (RTX 5060 Ti OR RTX 5060 OR RX 9060 XT) preço',
    ])
QUERIES.extend([
    '"PC gaming" "RTX 5070" Portugal comprar',
    '"computador gaming" "RTX 5070 Ti" Portugal',
    '"PC gaming" "RX 9070 XT" Portugal',
    '"computador gaming" "RTX 5060 Ti" 16GB Portugal',
    'PC gaming completo até 1400 euros Portugal',
])

GPU_PATTERNS = [
    ("RTX 5090", 32, 10), ("RTX 5080", 16, 9), ("RTX 5070 Ti", 16, 8),
    ("RTX 5070", 12, 7), ("RTX 5060 Ti", None, 5), ("RTX 5060", 8, 3),
    ("RTX 4090", 24, 10), ("RTX 4080 SUPER", 16, 9), ("RTX 4080", 16, 9),
    ("RTX 4070 Ti SUPER", 16, 8), ("RTX 4070 Ti", 12, 7),
    ("RTX 4070 SUPER", 12, 7), ("RTX 4070", 12, 6),
    ("RX 9070 XT", 16, 8), ("RX 9070", 16, 7), ("RX 9060 XT", None, 5),
    ("RX 7900 XTX", 24, 9), ("RX 7900 XT", 20, 8), ("RX 7800 XT", 16, 6),
    ("RX 7700 XT", 12, 5), ("RX 7600 XT", 16, 4)
]

def clean(value):
    value = re.sub(r"<[^>]+>", " ", value or "")
    return re.sub(r"\s+", " ", html.unescape(value)).strip()

def parse_price(value):
    if value is None:
        return None
    s = str(value).strip().replace("\u00a0", "").replace(" ", "").replace("€", "")
    if not re.fullmatch(r"[0-9][0-9.,]*", s):
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        p = s.split(",")
        s = ("".join(p[:-1]) + "." + p[-1]) if len(p[-1]) in (1, 2) else "".join(p)
    elif "." in s:
        p = s.split(".")
        if len(p[-1]) == 3:
            s = "".join(p)
    try:
        n = float(s)
        return round(n, 2) if 100 <= n <= 20000 else None
    except ValueError:
        return None

def host_allowed(url):
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in STORE_HOSTS)

def unwrap_bing(url):
    try:
        p = urllib.parse.urlparse(url)
        if "bing.com" not in (p.hostname or ""):
            return url
        q = urllib.parse.parse_qs(p.query)
        token = (q.get("u") or [""])[0]
        if token.startswith("a1"):
            token = token[2:]
        if token:
            decoded = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4)).decode("utf-8", "ignore")
            if decoded.startswith("http"):
                return decoded
    except Exception:
        pass
    return url

def request_page(url, timeout=16):
    req = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,*/*",
        "Accept-Language": "pt-PT,pt;q=0.9,en;q=0.7"
    })
    with urllib.request.urlopen(req, timeout=timeout) as response:
        body = response.read(3_000_000)
        charset = response.headers.get_content_charset() or "utf-8"
        return response.geturl(), body.decode(charset, errors="replace")

def fetch_search(query):
    url = "https://www.bing.com/search?" + urllib.parse.urlencode({
        "q": query, "format": "rss", "count": "25", "setlang": "pt-PT"
    })
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/rss+xml,application/xml"})
    with urllib.request.urlopen(req, timeout=22) as response:
        return ET.fromstring(response.read())

def walk(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk(child)

def product_data(page):
    name = None
    price = None
    currency = None
    stock = None
    seller = None
    scripts = re.findall(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script\s*>', page, re.I | re.S)
    for raw in scripts:
        try:
            obj = json.loads(html.unescape(raw.strip()))
        except Exception:
            continue
        for node in walk(obj):
            typ = node.get("@type", [])
            typ = typ if isinstance(typ, list) else [typ]
            if not any(str(t).lower() == "product" for t in typ):
                continue
            name = name or node.get("name")
            offers = node.get("offers", [])
            offers = offers if isinstance(offers, list) else [offers]
            for offer in offers:
                if not isinstance(offer, dict):
                    continue
                cur = str(offer.get("priceCurrency") or "").upper()
                raw_price = offer.get("price") or offer.get("lowPrice")
                if raw_price is None and isinstance(offer.get("priceSpecification"), dict):
                    raw_price = offer["priceSpecification"].get("price")
                if raw_price is not None and cur == "EUR":
                    parsed = parse_price(raw_price)
                    if parsed is not None:
                        price, currency = parsed, "EUR"
                av = str(offer.get("availability") or "").lower()
                if "instock" in av or "limitedavailability" in av:
                    stock = True
                elif "outofstock" in av or "soldout" in av:
                    stock = False
                sl = offer.get("seller")
                if isinstance(sl, dict):
                    seller = seller or sl.get("name")
            if price is not None:
                break

    def meta(pattern):
        m = re.search(pattern, page, re.I | re.S)
        return html.unescape(m.group(1)).strip() if m else None

    if price is None:
        raw = meta(r'<meta[^>]+(?:property|name)=["\']product:price:amount["\'][^>]+content=["\']([^"\']+)')
        cur = meta(r'<meta[^>]+(?:property|name)=["\']product:price:currency["\'][^>]+content=["\']([^"\']+)')
        if raw and cur and cur.upper() == "EUR":
            price, currency = parse_price(raw), "EUR"
    if stock is None:
        av = (meta(r'<meta[^>]+itemprop=["\']availability["\'][^>]+href=["\']([^"\']+)')
              or meta(r'"availability"\s*:\s*"([^"]+)"') or "").lower()
        if "instock" in av or "limitedavailability" in av:
            stock = True
        elif "outofstock" in av or "soldout" in av:
            stock = False
    return {
        "nome": clean(str(name)) if name else None,
        "preco": price, "moeda": currency, "stock": stock,
        "vendedor": clean(str(seller)) if seller else None
    }

def detect_gpu(text):
    u = (text or "").upper().replace("GEFORCE ", "")
    for model, vram, tier in GPU_PATTERNS:
        if model in u:
            if model == "RTX 5060 TI":
                m = re.search(r"RTX\s*5060\s*TI\D{0,8}(8|16)\s*GB", u)
                vram = int(m.group(1)) if m else None
            if model == "RX 9060 XT":
                m = re.search(r"RX\s*9060\s*XT\D{0,8}(8|16)\s*GB", u)
                vram = int(m.group(1)) if m else None
            return model, vram, tier
    return None, None, None

def make_record(title, snippet, url):
    text = f"{title} {snippet}"
    gpu, vram, tier = detect_gpu(text)
    is_pc = bool(re.search(r"\b(pc|computador|desktop|torre|gaming)\b", text, re.I))
    if not (gpu and is_pc and host_allowed(url)):
        return None
    return {
        "classificacao": "produto_a_validar",
        "pontuacao_triagem": 7,
        "titulo": clean(title), "resumo": clean(snippet)[:700],
        "url_origem": url, "url_produto_direto": url,
        "dominio_origem": urllib.parse.urlparse(url).hostname or "",
        "preco_mencionado_eur": None, "preco_confirmado": False,
        "stock_confirmado": False, "vendedor_confirmado": False,
        "portes_confirmados": False, "gpu": gpu, "vram_gb": vram,
        "nivel_4k_orientativo": tier, "cpu": None, "ram_gb": None, "ssd_gb": None,
        "idade_dias": 0, "sinais": {"pc_completo": True, "gpu_identificada": True, "loja_reconhecida": True},
        "validacao_pendente": ["preco atual", "stock", "vendedor", "portes", "historico de preco"]
    }

def validate(record):
    try:
        final_url, page = request_page(record["url_produto_direto"])
        if not host_allowed(final_url):
            record["validacao_pendente"] = ["redirecionamento para dominio nao autorizado"]
            return record
        record["url_produto_direto"] = final_url
        record["url_origem"] = final_url
        record["dominio_origem"] = urllib.parse.urlparse(final_url).hostname or ""
        data = product_data(page)
        if data["nome"]:
            record["titulo"] = data["nome"]
        combined = record["titulo"] + " " + clean(page[:250000])
        gpu, vram, tier = detect_gpu(combined)
        if gpu:
            record["gpu"], record["vram_gb"], record["nivel_4k_orientativo"] = gpu, vram, tier
        # A página tem de descrever um computador completo, não uma gráfica isolada.
        if not re.search(r"\b(pc|computador|desktop|torre)\b", record["titulo"] + " " + clean(page[:100000]), re.I):
            record["classificacao"] = "rejeitado_nao_e_pc_completo"
            record["validacao_pendente"] = ["pagina nao identificada como computador completo"]
            return record
        if data["preco"] is not None:
            record["preco_mencionado_eur"] = data["preco"]
            record["preco_confirmado"] = True
            record["moeda_preco"] = "EUR"
            record["fonte_preco"] = "dados estruturados da pagina do produto"
        if data["stock"] is not None:
            record["stock_confirmado"] = True
            record["em_stock"] = data["stock"]
        if data["vendedor"]:
            record["vendedor"] = data["vendedor"]
            record["vendedor_confirmado"] = True
        if record["preco_confirmado"] and record["preco_mencionado_eur"] > MAX_PRICE:
            record["classificacao"] = "acima_do_orcamento"
        elif record["preco_confirmado"] and record.get("em_stock"):
            record["classificacao"] = "preco_e_stock_confirmados"
        elif record["preco_confirmado"]:
            record["classificacao"] = "preco_confirmado_stock_por_verificar"
        else:
            record["classificacao"] = "produto_sem_preco_confirmado"
        record["validacao_pendente"] = []
        if not record["preco_confirmado"]: record["validacao_pendente"].append("preco nao encontrado")
        if not record["stock_confirmado"]: record["validacao_pendente"].append("stock nao confirmado")
        if not record["vendedor_confirmado"]: record["validacao_pendente"].append("vendedor nao confirmado")
        record["validacao_pendente"].append("portes e historico de preco nao verificados")
    except Exception as exc:
        record["erro_validacao_loja"] = str(exc)[:180]
        record["validacao_pendente"] = ["pagina inacessivel/bloqueada", "preco e stock por confirmar"]
    return record

def main():
    discovered = {}
    errors = []
    completed = 0
    now = datetime.now(timezone.utc)
    for query in QUERIES:
        try:
            feed = fetch_search(query)
            completed += 1
            for item in feed.findall(".//item"):
                title = clean(item.findtext("title", ""))
                snippet = clean(item.findtext("description", ""))
                raw_url = item.findtext("link", "")
                url = unwrap_bing(raw_url)
                if not host_allowed(url):
                    continue
                rec = make_record(title, snippet, url)
                if rec:
                    discovered[url.split("?")[0]] = rec
        except Exception as exc:
            errors.append({"consulta": query, "erro": str(exc)[:180]})
        time.sleep(0.35)

    candidates = list(discovered.values())[:MAX_PAGES]
    results = []
    for rec in candidates:
        results.append(validate(rec))
        time.sleep(0.55)

    # Deduplicar e ordenar: apenas preço confirmado e <= orçamento pode ser promoção.
    results.sort(key=lambda x: (
        x.get("classificacao") == "preco_e_stock_confirmados",
        x.get("preco_confirmado", False) and x.get("preco_mencionado_eur", 999999) <= MAX_PRICE,
        x.get("preco_confirmado", False),
        x.get("pontuacao_triagem", 0)
    ), reverse=True)
    counts = {}
    for rec in results:
        k = rec["classificacao"]
        counts[k] = counts.get(k, 0) + 1

    output = {
        "versao": VERSION,
        "atualizado_em_utc": now.isoformat(),
        "fonte": "Bing Web RSS para descobrir páginas diretas de produto + validação nos sites das lojas",
        "idade_maxima_dias": MAX_AGE_DAYS,
        "orcamento_maximo_eur": MAX_PRICE,
        "consultas_planeadas": len(QUERIES),
        "consultas_concluidas": completed,
        "consultas_com_erro": len(errors),
        "paginas_produto_encontradas": len(discovered),
        "paginas_loja_analisadas": len(results),
        "total_pistas": len(results),
        "contagem_por_classificacao": counts,
        "nota": "Só são promoções os computadores completos com preço atual confirmado na página da loja e dentro de 1400 EUR. Resultados sem preço são pistas, não ofertas. Histórico de preços e portes ainda não são verificados.",
        "erros": errors,
        "ofertas": results
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    good = sum(1 for x in results if x.get("preco_confirmado") and x.get("preco_mencionado_eur", 999999) <= MAX_PRICE and x.get("em_stock"))
    print(f"PromoPC 4K {VERSION}: {len(results)} páginas de produto; {completed}/{len(QUERIES)} pesquisas; {len(errors)} erros.")
    print(f"PCs <= {MAX_PRICE:.0f} EUR com preço e stock confirmados: {good}")
    print("Contagem:", counts)

if __name__ == "__main__":
    main()
