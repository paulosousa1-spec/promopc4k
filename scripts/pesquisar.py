#!/usr/bin/env python3
# PromoPC 4K - pesquisa de computadores e validacao de paginas de lojas
# Versao 0.5.0
#
# Google News e usado apenas para descobrir pistas. O preco/stock so e
# confirmado quando extraido de metadados estruturados da pagina da loja.
# Acesso bloqueado, paginas dinamicas ou dados ambiguos ficam por verificar.

import json
import re
import time
import html
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

VERSION = "0.5.0"
MAX_PRICE = 1400.0
MAX_AGE_DAYS = 30
OUTPUT = Path("dados/ofertas.json")
USER_AGENT = "Mozilla/5.0 (compatible; PromoPC4K/0.5; +https://github.com/paulosousa1-spec/promopc4k)"

# Portugal apenas: nao pesquisar lojas espanholas nem resultados .es.
QUERIES = [
    'site:globaldata.pt computador gaming RTX 5070 OR RTX 5070 Ti OR RX 9070 XT',
    'site:pcdiga.com computador gaming RTX 5070 OR RTX 5070 Ti OR RX 9070 XT',
    'site:worten.pt computador gaming RTX 5070 OR RTX 5070 Ti OR RX 9070 XT',
    'site:fnac.pt desktop gaming RTX 5070 OR RTX 5070 Ti OR RX 9070 XT',
    'site:mediamarkt.pt PC gaming RTX 5070 OR RTX 5070 Ti OR RX 9070 XT',
    'site:kuantokusta.pt computador gaming RTX 5070 OR RTX 5070 Ti',
    'site:amazon.pt computador gaming RTX 5070 Portugal',
    '"PC gaming" RTX 5070 Ti preço Portugal',
    '"PC gaming" RTX 5070 preço Portugal',
    '"PC gaming" RX 9070 XT preço Portugal',
    '"computador gaming" RTX 5080 Portugal preço',
    '"computador gaming" RTX 5090 Portugal preço',
    'site:globaldata.pt "computador gaming" promoção',
    'site:pcdiga.com "computador gaming" promoção',
    'site:worten.pt "computador gaming" promoção',
    'site:fnac.pt "desktop gaming" promoção',
]

# Só aceitamos hosts portugueses; Amazon.es fica de fora apesar de vender para PT.
STORE_HOSTS = (
    "globaldata.pt", "pcdiga.com", "worten.pt", "fnac.pt",
    "mediamarkt.pt", "kuantokusta.pt", "amazon.pt"
)

GPU_PATTERNS = [
    ("RTX 5090", 32, 10), ("RTX 5080", 16, 9), ("RTX 5070 Ti", 16, 8),
    ("RTX 5070", 12, 7), ("RTX 5060 Ti", None, 5), ("RTX 5060", 8, 3),
    ("RTX 4090", 24, 10), ("RTX 4080 SUPER", 16, 9), ("RTX 4080", 16, 9),
    ("RTX 4070 Ti SUPER", 16, 8), ("RTX 4070 Ti", 12, 7),
    ("RTX 4070 SUPER", 12, 7), ("RTX 4070", 12, 6),
    ("RX 9070 XT", 16, 8), ("RX 9070", 16, 7),
    ("RX 9060 XT", None, 5), ("RX 7900 XTX", 24, 9),
    ("RX 7900 XT", 20, 8), ("RX 7800 XT", 16, 6),
]

def clean_html(value):
    value = re.sub(r"<[^>]+>", " ", value or "")
    return re.sub(r"\s+", " ", html.unescape(value)).strip()

def parse_date(value):
    try:
        dt = parsedate_to_datetime(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None

def parse_price(value):
    if value is None:
        return None
    s = str(value).strip().replace("\u00a0", "").replace(" ", "")
    if not re.fullmatch(r"[0-9][0-9.,]*", s):
        return None
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        parts = s.split(",")
        s = ("".join(parts[:-1]) + "." + parts[-1]) if len(parts[-1]) in (1, 2) else "".join(parts)
    elif "." in s:
        parts = s.split(".")
        if len(parts[-1]) == 3:
            s = "".join(parts)
    try:
        p = float(s)
        return round(p, 2) if 100 <= p <= 15000 else None
    except ValueError:
        return None

def detect_gpu(text):
    upper = (text or "").upper().replace("GEFORCE ", "")
    for model, default_vram, tier in GPU_PATTERNS:
        if model.upper() in upper:
            vram = default_vram
            if model.upper() == "RTX 5060 TI":
                m = re.search(r"RTX\s*5060\s*TI\D{0,8}(8|16)\s*GB", upper)
                vram = int(m.group(1)) if m else None
            elif model.upper() == "RX 9060 XT":
                m = re.search(r"RX\s*9060\s*XT\D{0,8}(8|16)\s*GB", upper)
                vram = int(m.group(1)) if m else None
            return {"modelo": model, "vram_gb": vram, "nivel_4k_orientativo": tier}
    return {"modelo": None, "vram_gb": None, "nivel_4k_orientativo": None}

def extract_specs(text):
    t = text or ""
    gpu = detect_gpu(t)
    ram = None
    m = re.search(r"\b(16|32|64|96|128)\s*GB\s*(?:DDR[45]\s*)?RAM\b|\b(16|32|64|96|128)\s*GB\s*DDR[45]\b", t, re.I)
    if m:
        ram = int(m.group(1) or m.group(2))
    ssd = None
    m = re.search(r"\b(256|512|1000|1024|2000|2048|4000)\s*GB\s*(?:NVME\s*)?SSD\b|\b(1|2|4)\s*TB\s*(?:NVME\s*)?SSD\b", t, re.I)
    if m:
        ssd = int(m.group(1)) if m.group(1) else int(m.group(2)) * 1000
    cm = re.search(r"\b(Ryzen\s*[3579]\s*\d{4,5}[A-Z0-9]*|Core\s*Ultra\s*[579]\s*\d{3,4}[A-Z]*|Core\s*i[3579]-?\d{4,5}[A-Z]*)\b", t, re.I)
    return {"gpu": gpu, "ram_gb": ram, "ssd_gb": ssd, "cpu": cm.group(1) if cm else None}

def host_allowed(url):
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in STORE_HOSTS)

def request_page(url, timeout=18):
    req = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "pt-PT,pt;q=0.9,en;q=0.7"
    })
    with urllib.request.urlopen(req, timeout=timeout) as response:
        data = response.read(2_500_000)
        charset = response.headers.get_content_charset() or "utf-8"
        return response.geturl(), data.decode(charset, errors="replace")

def resolve_news_link(url):
    try:
        final_url, page = request_page(url, timeout=15)
        if host_allowed(final_url):
            return final_url
        # Algumas respostas do Google News mantem o URL intermédio e expõem o destino num link.
        for candidate in re.findall(r'https?://[^"\'<> ]+', page):
            candidate = html.unescape(candidate).replace("\\u003d", "=").replace("\\u0026", "&")
            if host_allowed(candidate):
                return candidate.rstrip("),;")
        return None
    except Exception:
        return None

def walk_json(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from walk_json(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk_json(child)

def product_metadata(page):
    # Devolve apenas valores presentes em dados estruturados / meta tags da pagina.
    price = None
    currency = None
    availability = None
    seller = None
    product_name = None

    scripts = re.findall(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script\s*>', page, re.I | re.S)
    for raw in scripts:
        try:
            obj = json.loads(html.unescape(raw.strip()))
        except Exception:
            continue
        for node in walk_json(obj):
            typ = node.get("@type", "")
            types = typ if isinstance(typ, list) else [typ]
            if any(str(t).lower() == "product" for t in types):
                product_name = product_name or node.get("name")
                offers = node.get("offers", {})
                offers = offers if isinstance(offers, list) else [offers]
                for offer in offers:
                    if not isinstance(offer, dict):
                        continue
                    cur = offer.get("priceCurrency") or offer.get("priceCurrencyCode")
                    raw_price = offer.get("price") or offer.get("lowPrice")
                    if raw_price is None and isinstance(offer.get("priceSpecification"), dict):
                        raw_price = offer["priceSpecification"].get("price")
                    if raw_price is not None and cur:
                        currency = str(cur).upper()
                        price = parse_price(raw_price) if currency == "EUR" else None
                        availability = offer.get("availability")
                        sl = offer.get("seller")
                        if isinstance(sl, dict):
                            seller = sl.get("name")
                        break
                if price is not None or availability:
                    break

    def meta(pattern):
        m = re.search(pattern, page, re.I | re.S)
        return html.unescape(m.group(1)).strip() if m else None

    if price is None:
        raw = meta(r'<meta[^>]+(?:property|name)=["\']product:price:amount["\'][^>]+content=["\']([^"\']+)')
        if raw:
            cur = meta(r'<meta[^>]+(?:property|name)=["\']product:price:currency["\'][^>]+content=["\']([^"\']+)')
            if cur and cur.upper() == "EUR":
                currency, price = "EUR", parse_price(raw)
    if price is None:
        raw = meta(r'<meta[^>]+itemprop=["\']price["\'][^>]+content=["\']([^"\']+)')
        cur = meta(r'<meta[^>]+itemprop=["\']priceCurrency["\'][^>]+content=["\']([^"\']+)')
        if raw and cur and cur.upper() == "EUR":
            currency, price = "EUR", parse_price(raw)

    if availability is None:
        availability = meta(r'<meta[^>]+itemprop=["\']availability["\'][^>]+href=["\']([^"\']+)')
    if availability is None:
        availability = meta(r'"availability"\s*:\s*"([^"]+)"')
    avail_text = str(availability or "").lower()
    stock = True if "instock" in avail_text or "limitedavailability" in avail_text else (False if "outofstock" in avail_text or "soldout" in avail_text else None)

    return {
        "nome": clean_html(str(product_name)) if product_name else None,
        "preco": price,
        "moeda": currency,
        "stock": stock,
        "vendedor": clean_html(str(seller)) if seller else None,
        "fonte_preco": "metadados da pagina da loja" if price is not None else None
    }

def classify(title, snippet, news_url, published):
    text = f"{title} {snippet}"
    specs = extract_specs(text)
    is_pc = bool(re.search(r"\b(pc|ordenador|computador|desktop|torre)\b", text, re.I))
    has_gpu = specs["gpu"]["modelo"] is not None
    age = max(0, (datetime.now(timezone.utc) - published).days) if published else None
    return {
        "classificacao": "computador_a_validar" if is_pc and has_gpu else "rever_relevancia",
        "pontuacao_triagem": (3 if is_pc else 0) + (4 if has_gpu else 0),
        "titulo": title,
        "resumo": snippet[:700],
        "url_origem": news_url,
        "url_produto_direto": None,
        "dominio_origem": "news.google.com",
        "preco_mencionado_eur": None,
        "preco_confirmado": False,
        "stock_confirmado": False,
        "vendedor_confirmado": False,
        "portes_confirmados": False,
        "gpu": specs["gpu"]["modelo"],
        "vram_gb": specs["gpu"]["vram_gb"],
        "nivel_4k_orientativo": specs["gpu"]["nivel_4k_orientativo"],
        "cpu": specs["cpu"],
        "ram_gb": specs["ram_gb"],
        "ssd_gb": specs["ssd_gb"],
        "idade_dias": age,
        "sinais": {"pc_completo": is_pc, "gpu_identificada": has_gpu, "loja_reconhecida": False},
        "validacao_pendente": ["preco atual", "stock", "vendedor", "portes", "historico de preco"]
    }

def validate_store_page(record):
    direct = resolve_news_link(record["url_origem"])
    if not direct:
        record["validacao_pendente"] = ["link direto da loja nao resolvido", "preco", "stock"]
        return record
    record["url_produto_direto"] = direct
    record["dominio_origem"] = urllib.parse.urlparse(direct).hostname or ""
    record["sinais"]["loja_reconhecida"] = True
    try:
        final_url, page = request_page(direct)
        if host_allowed(final_url):
            record["url_produto_direto"] = final_url
        data = product_metadata(page)
        if data["nome"]:
            record["titulo"] = data["nome"]
        if data["preco"] is not None:
            record["preco_mencionado_eur"] = data["preco"]
            record["preco_confirmado"] = True
            record["moeda_preco"] = "EUR"
            record["fonte_preco"] = data["fonte_preco"]
        if data["stock"] is not None:
            record["stock_confirmado"] = True
            record["em_stock"] = data["stock"]
        if data["vendedor"]:
            record["vendedor"] = data["vendedor"]
            record["vendedor_confirmado"] = True
        if record["preco_confirmado"] and record["stock_confirmado"] and record.get("em_stock"):
            record["classificacao"] = "preco_e_stock_confirmados"
        elif record["preco_confirmado"] and record.get("em_stock") is False:
            record["classificacao"] = "sem_stock"
        elif record["preco_confirmado"]:
            record["classificacao"] = "preco_confirmado_stock_por_verificar"
        record["validacao_pendente"] = []
        if not record["preco_confirmado"]: record["validacao_pendente"].append("preco nao encontrado nos metadados")
        if not record["stock_confirmado"]: record["validacao_pendente"].append("stock nao confirmado")
        if not record["vendedor_confirmado"]: record["validacao_pendente"].append("vendedor nao confirmado")
        record["validacao_pendente"].append("portes e historico de preco")
    except Exception as exc:
        record["erro_validacao_loja"] = str(exc)[:180]
        record["validacao_pendente"] = ["pagina da loja inacessivel ou bloqueada", "preco", "stock"]
    return record

def fetch_feed(query):
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode({
        "q": query, "hl": "pt-PT", "gl": "PT", "ceid": "PT:pt-PT"
    })
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=20) as response:
        return ET.fromstring(response.read())

def main():
    all_items = {}
    errors = []
    completed = 0
    now = datetime.now(timezone.utc)
    for query in QUERIES:
        try:
            root = fetch_feed(query)
            completed += 1
            for item in root.findall(".//item"):
                title = clean_html(item.findtext("title", ""))
                snippet = clean_html(item.findtext("description", ""))
                link = item.findtext("link", "")
                published = parse_date(item.findtext("pubDate", ""))
                if not title or not link or not published:
                    continue
                age = (now - published).days
                if age < 0 or age > MAX_AGE_DAYS:
                    continue
                rec = classify(title, snippet, link, published)
                if rec["classificacao"] == "rever_relevancia":
                    continue
                key = (title.lower(), link)
                rec["publicado_em_utc"] = published.isoformat()
                all_items[key] = rec
        except Exception as exc:
            errors.append({"consulta": query, "erro": str(exc)[:250]})
        time.sleep(0.7)

    # Validar no maximo 35 paginas por execucao para respeitar lojas e limites gratuitos.
    candidates = sorted(all_items.values(), key=lambda x: (x["pontuacao_triagem"], x["publicado_em_utc"]), reverse=True)[:35]
    validated = []
    for rec in candidates:
        validated.append(validate_store_page(rec))
        time.sleep(0.8)

    # Nao transformar uma pista sem preco em promocao.
    validated.sort(key=lambda x: (
        x.get("preco_confirmado", False) and x.get("stock_confirmado", False) and x.get("em_stock", False),
        x.get("preco_confirmado", False),
        x["pontuacao_triagem"],
        x["publicado_em_utc"]
    ), reverse=True)

    counts = {}
    for rec in validated:
        c = rec["classificacao"]
        counts[c] = counts.get(c, 0) + 1

    output = {
        "versao": VERSION,
        "atualizado_em_utc": now.isoformat(),
        "fonte": "Google News RSS para descoberta + paginas das lojas para validacao",
        "idade_maxima_dias": MAX_AGE_DAYS,
        "orcamento_maximo_eur": MAX_PRICE,
        "consultas_planeadas": len(QUERIES),
        "consultas_concluidas": completed,
        "consultas_com_erro": len(errors),
        "paginas_loja_analisadas": len(validated),
        "total_pistas": len(validated),
        "contagem_por_classificacao": counts,
        "nota": "Preco confirmado apenas quando lido de metadados da pagina da loja em EUR. Stock so confirmado quando a pagina declara disponibilidade. Resultados sem estes dados sao pistas, nao ofertas confirmadas.",
        "erros": errors,
        "ofertas": validated
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"PromoPC 4K {VERSION}: {len(validated)} produtos; {completed}/{len(QUERIES)} pesquisas; {len(errors)} erros.")
    print("Precos confirmados:", counts.get("preco_confirmado_stock_por_verificar", 0) + counts.get("preco_e_stock_confirmados", 0) + counts.get("sem_stock", 0))
    print("Preco e stock confirmados:", counts.get("preco_e_stock_confirmados", 0))
    print("Ficheiro atualizado:", OUTPUT)

if __name__ == "__main__":
    main()
