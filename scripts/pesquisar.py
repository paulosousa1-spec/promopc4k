#!/usr/bin/env python3
# PromoPC 4K - recolha e triagem de pistas publicas
# Versao 0.4.0
#
# IMPORTANTE:
# - Google News RSS fornece pistas, nao um catalogo de produtos.
# - O script NAO confirma stock, preco atual, vendedor, portes, cupoes ou historico.
# - Especificacoes so sao extraidas quando aparecem explicitamente no titulo/snippet.
# - Campos desconhecidos ficam null / "por_verificar"; nunca sao inventados.

import json
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

VERSION = "0.4.0"
MAX_PRICE = 1400.0
MAX_AGE_DAYS = 30
OUTPUT = Path("dados/ofertas.json")

QUERIES = [
    '"PC gaming" RTX 5070 oferta España when:30d',
    '"PC gaming" RTX 5070 oferta Portugal when:30d',
    '"PC gaming" RTX 5070 Ti oferta España when:30d',
    '"PC gaming" RTX 5070 Ti oferta Portugal when:30d',
    '"PC gaming" RTX 5060 Ti 16GB oferta España when:30d',
    '"PC gaming" RTX 5060 Ti 16GB oferta Portugal when:30d',
    '"ordenador gaming" RTX 5080 oferta España when:30d',
    '"PC gaming" RTX 5080 oferta Portugal when:30d',
    '"PC gaming" RX 9070 XT oferta España when:30d',
    '"PC gaming" RX 9070 XT oferta Portugal when:30d',
    'site:pccomponentes.com PC gaming RTX oferta when:30d',
    'site:amazon.es PC gaming RTX oferta when:30d',
    'site:globaldata.pt computador gaming RTX promoção when:30d',
    'site:pcdiga.com computador gaming RTX promoção when:30d',
    'site:fnac.pt computador gaming RTX promoção when:30d',
    'site:worten.pt computador gaming RTX promoção when:30d',
    'site:mediamarkt.es PC gaming RTX oferta when:30d',
    'site:amazon.es "RTX 5070 Ti" ordenador gaming when:30d',
]

STORE_DOMAINS = (
    "amazon.", "pccomponentes.", "globaldata.", "pcdiga.", "fnac.",
    "worten.", "mediamarkt.", "mediamarkt.", "darty.", "caseking.",
    "neobyte.", "coolmod.", "powerplanet.", "xtremmedia.", "ensun."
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
    return re.sub(r"\s+", " ", value).strip()

def parse_date(value):
    try:
        dt = parsedate_to_datetime(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None

def parse_price(text):
    # Reconhece formatos PT/ES: 1.399 €, 1 399 €, 1399 €, 1.399,99 €.
    patterns = [
        r"(?:€|EUR)\s*([0-9][0-9., ]*)",
        r"([0-9][0-9., ]*)\s*(?:€|EUR)",
    ]
    for pattern in patterns:
        m = re.search(pattern, text or "", re.I)
        if m:
            raw = m.group(1).replace(" ", "")
            if "," in raw and "." in raw:
                if raw.rfind(",") > raw.rfind("."):
                    raw = raw.replace(".", "").replace(",", ".")
                else:
                    raw = raw.replace(",", "")
            elif "," in raw:
                parts = raw.split(",")
                raw = ("".join(parts[:-1]) + "." + parts[-1]) if len(parts[-1]) == 2 else "".join(parts)
            elif "." in raw:
                parts = raw.split(".")
                raw = "".join(parts) if len(parts[-1]) == 3 else raw
            try:
                price = float(raw)
                if 100 <= price <= 15000:
                    return round(price, 2)
            except ValueError:
                pass
    return None

def detect_gpu(text):
    upper = (text or "").upper().replace("GEFORCE ", "")
    for model, default_vram, tier in GPU_PATTERNS:
        if model.upper() in upper:
            vram = default_vram
            # Variantes com VRAM ambigua: só assumir se o texto indicar.
            if model.upper() == "RTX 5060 TI":
                near_gpu = re.search(r"RTX\s*5060\s*TI\D{0,8}(8|16)\s*GB", upper)
                vram = int(near_gpu.group(1)) if near_gpu else None
            elif model.upper() == "RX 9060 XT":
                near_gpu = re.search(r"RX\s*9060\s*XT\D{0,8}(8|16)\s*GB", upper)
                vram = int(near_gpu.group(1)) if near_gpu else None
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
        if m.group(1): ssd = int(m.group(1))
        elif m.group(2): ssd = int(m.group(2)) * 1000
    cpu_match = re.search(r"\b(Ryzen\s*[3579]\s*\d{4,5}[A-Z0-9]*|Core\s*Ultra\s*[579]\s*\d{3,4}[A-Z]*|Core\s*i[3579]-?\d{4,5}[A-Z]*)\b", t, re.I)
    cpu = cpu_match.group(1) if cpu_match else None
    return {"gpu": gpu, "ram_gb": ram, "ssd_gb": ssd, "cpu": cpu}

def classify(title, snippet, link, published):
    text = f"{title} {snippet}"
    lower = text.lower()
    host = urllib.parse.urlparse(link).netloc.lower()
    specs = extract_specs(text)
    price = parse_price(text)
    is_pc = bool(re.search(r"\b(pc|ordenador|computador|desktop|torre)\b", lower))
    has_gpu = specs["gpu"]["modelo"] is not None
    promo = bool(re.search(r"\b(oferta|promo|desconto|rebaja|descuento|cup[oó]n|black friday|liquidaci[oó]n|menos euros)\b", lower))
    news_noise = bool(re.search(r"\b(an[aá]lisis|review|not[ií]cias|noticias|rumor|benchmark|driver|lançamento de jogo|lanzamiento de juego)\b", lower))
    store = any(d in host for d in STORE_DOMAINS)
    age_days = None
    if published:
        age_days = max(0, (datetime.now(timezone.utc) - published).days)

    score = 0
    if is_pc: score += 3
    if has_gpu: score += 4
    if store: score += 3
    if promo: score += 2
    if price is not None: score += 2
    if specs["ram_gb"] == 32: score += 1
    if specs["ssd_gb"] and specs["ssd_gb"] >= 1000: score += 1
    if specs["gpu"]["nivel_4k_orientativo"] and specs["gpu"]["nivel_4k_orientativo"] >= 8: score += 2
    if news_noise: score -= 5
    if not is_pc: score -= 3

    if not is_pc or not has_gpu or news_noise:
        classification = "rever_relevancia"
    elif price is not None and price <= MAX_PRICE and specs["gpu"]["nivel_4k_orientativo"] and specs["gpu"]["nivel_4k_orientativo"] >= 7:
        classification = "candidato_forte_a_validar"
    elif price is not None and price > MAX_PRICE:
        classification = "acima_do_orcamento"
    else:
        classification = "computador_a_validar"

    # Nao tratar o URL Google News como URL de produto.
    direct_url = link if not ("news.google.com" in host) else None
    return {
        "classificacao": classification,
        "pontuacao_triagem": score,
        "titulo": title,
        "resumo": snippet[:700],
        "url_origem": link,
        "url_produto_direto": direct_url,
        "dominio_origem": host,
        "preco_mencionado_eur": price,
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
        "idade_dias": age_days,
        "sinais": {
            "pc_completo": is_pc, "gpu_identificada": has_gpu,
            "termos_promocionais": promo, "loja_reconhecida": store,
            "conteudo_potencialmente_editorial": news_noise
        },
        "validacao_pendente": [
            "preco atual na loja", "stock", "vendedor e expedicao",
            "portes", "configuracao completa", "historico de preco",
            "condicoes de cupoes ou cashback"
        ]
    }

def fetch_feed(query):
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode({
        "q": query, "hl": "pt-PT", "gl": "PT", "ceid": "PT:pt-PT"
    })
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 PromoPC4K/0.4.0"})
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
                record = classify(title, snippet, link, published)
                key = (title.lower(), link)
                if key not in all_items or record["pontuacao_triagem"] > all_items[key]["pontuacao_triagem"]:
                    record["publicado_em_utc"] = published.isoformat()
                    all_items[key] = record
        except Exception as exc:
            errors.append({"consulta": query, "erro": str(exc)[:300]})
        time.sleep(0.35)

    items = sorted(all_items.values(), key=lambda x: (
        x["classificacao"] == "candidato_forte_a_validar",
        x["pontuacao_triagem"],
        x["publicado_em_utc"]
    ), reverse=True)

    counts = {}
    for item in items:
        counts[item["classificacao"]] = counts.get(item["classificacao"], 0) + 1

    output = {
        "versao": VERSION,
        "atualizado_em_utc": now.isoformat(),
        "fonte": "Google News RSS - pistas publicas, nao catalogo oficial",
        "idade_maxima_dias": MAX_AGE_DAYS,
        "orcamento_maximo_eur": MAX_PRICE,
        "consultas_planeadas": len(QUERIES),
        "consultas_concluidas": completed,
        "consultas_com_erro": len(errors),
        "total_pistas": len(items),
        "contagem_por_classificacao": counts,
        "nota": "Triagem automatica. Nenhum preco, stock, vendedor, portes ou desconto e confirmado por este script.",
        "erros": errors,
        "ofertas": items
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"PromoPC 4K {VERSION}: {len(items)} pistas; {completed}/{len(QUERIES)} consultas; {len(errors)} erros.")
    print("Candidatos fortes a validar:", counts.get("candidato_forte_a_validar", 0))
    print("Ficheiro atualizado:", OUTPUT)

if __name__ == "__main__":
    main()
