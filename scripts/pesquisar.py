#!/usr/bin/env python3
# PromoPC 4K - recolha gratuita de pistas públicas
# Versão 0.2.1
#
# Usa feeds RSS públicos do Google News como fonte de pistas.
# NÃO confirma preços, stock, vendedor, portes ou condições.
# Os resultados devem ser verificados manualmente na loja.

import json
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

VERSION = "0.2.1"
OUTPUT = Path("dados/ofertas.json")
USER_AGENT = "PromoPC4K/0.2.1 (personal price-watch project)"
MAX_PER_QUERY = 20

QUERIES = [
    ("PT", 'PC gaming RTX 5070 promoção Portugal'),
    ("PT", 'computador gaming RTX 5070 desconto Portugal'),
    ("PT", 'PC gaming RTX 5060 Ti 16GB promoção Portugal'),
    ("PT", 'computador gaming 4K promoção Portugal'),
    ("PT", 'site:globaldata.pt PC gaming promoção'),
    ("PT", 'site:pcdiga.com computador gaming promoção'),
    ("PT", 'site:worten.pt PC gaming RTX promoção'),
    ("ES", 'PC gaming RTX 5070 oferta España'),
    ("ES", 'ordenador gaming RTX 5070 descuento España'),
    ("ES", 'PC gaming RTX 5060 Ti 16GB oferta España'),
    ("ES", 'site:pccomponentes.com PC gaming RTX oferta'),
    ("ES", 'site:mediamarkt.es ordenador gaming RTX oferta'),
]

SHOP_DOMAINS = (
    "globaldata.pt", "pcdiga.com", "worten.pt", "fnac.pt",
    "pccomponentes.com", "mediamarkt.es", "amazon.es",
    "coolmod.com", "neobyte.es", "alternate.es", "caseking.de",
)

def clean_text(value):
    value = re.sub(r"<[^>]+>", " ", value or "")
    value = re.sub(r"\s+", " ", value)
    return value.strip()

def make_feed_url(query, market):
    if market == "ES":
        params = {"q": query, "hl": "es", "gl": "ES", "ceid": "ES:es"}
    else:
        params = {"q": query, "hl": "pt-PT", "gl": "PT", "ceid": "PT:pt"}
    return "https://news.google.com/rss/search?" + urllib.parse.urlencode(params)

def fetch_feed(url):
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
        },
    )
    with urllib.request.urlopen(request, timeout=25) as response:
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status}")
        return response.read()

def parse_feed(xml_bytes, market, query):
    root = ET.fromstring(xml_bytes)
    items = []
    for item in root.findall(".//item")[:MAX_PER_QUERY]:
        title = clean_text(item.findtext("title"))
        link = (item.findtext("link") or "").strip()
        description = clean_text(item.findtext("description"))
        pub_date = (item.findtext("pubDate") or "").strip()
        source_node = item.find("source")
        publisher = clean_text(source_node.text if source_node is not None else "")
        if not title or not link:
            continue
        items.append({
            "mercado": market,
            "consulta": query,
            "titulo": title,
            "publicador": publisher or None,
            "url": link,
            "data_publicacao": pub_date or None,
            "resumo": description[:600] or None,
            "preco_indicado_eur": None,
            "preco_verificado": False,
            "stock_verificado": False,
            "estado": "pista_nao_verificada",
            "fonte": "Google News RSS",
        })
    return items

def is_relevant(item):
    text = (item["titulo"] + " " + (item["resumo"] or "")).lower()
    terms = ("gaming", "gamer", "rtx", "geforce", "pc sobremesa",
             "ordenador", "computador", "desktop", "5070", "5060", "5080")
    return any(term in text for term in terms)

def main():
    all_items = []
    errors = []
    successful_queries = 0

    for market, query in QUERIES:
        try:
            xml_bytes = fetch_feed(make_feed_url(query, market))
            results = parse_feed(xml_bytes, market, query)
            successful_queries += 1
            all_items.extend(item for item in results if is_relevant(item))
            print(f"[OK] {market} | {query} | {len(results)} resultados RSS")
        except Exception as exc:
            errors.append({"mercado": market, "consulta": query, "erro": str(exc)})
            print(f"[ERRO] {market} | {query} | {exc}")
        time.sleep(0.8)

    # Remove duplicados por URL, mantendo a primeira ocorrência.
    unique = []
    seen = set()
    for item in all_items:
        key = item["url"].split("&ved=")[0]
        if key not in seen:
            seen.add(key)
            unique.append(item)

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "versao": VERSION,
        "atualizado_em_utc": datetime.now(timezone.utc).isoformat(),
        "fonte": "Google News RSS (pistas públicas; feed não oficial para pesquisa de produtos)",
        "consultas_planeadas": len(QUERIES),
        "consultas_concluidas": successful_queries,
        "consultas_com_erro": len(errors),
        "total_pistas": len(unique),
        "aviso": (
            "As pistas não são ofertas confirmadas. O programa não verifica preço, "
            "disponibilidade, vendedor, portes, cupões ou condições. Abrir o link e "
            "confirmar tudo na loja antes de considerar uma compra."
        ),
        "erros": errors,
        "ofertas": unique,
    }
    OUTPUT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"PromoPC 4K v{VERSION}")
    print(f"Consultas concluídas: {successful_queries}/{len(QUERIES)}")
    print(f"Consultas com erro: {len(errors)}")
    print(f"Pistas recolhidas: {len(unique)}")
    print(f"Resultados: {OUTPUT.as_posix()}")

    # Falha apenas se TODAS as consultas falharem: assim o GitHub mostra
    # claramente problemas de acesso, em vez de fingir que houve zero resultados.
    if successful_queries == 0:
        raise SystemExit("Todas as consultas falharam; verificar os erros acima.")

if __name__ == "__main__":
    main()
