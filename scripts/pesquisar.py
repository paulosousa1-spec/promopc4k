#!/usr/bin/env python3
# PromoPC 4K - recolha gratuita e filtragem de pistas públicas
# Versão 0.3.0
#
# Usa Google News RSS como fonte de pistas, não como catálogo de lojas.
# Filtra resultados antigos e dá prioridade a páginas/notícias com sinais
# de produto completo e de preço/promoção.
# NÃO confirma preço, stock, vendedor, portes, cupões ou condições.

import json
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path

VERSION = "0.3.0"
OUTPUT = Path("dados/ofertas.json")
USER_AGENT = "PromoPC4K/0.3.0 (personal price-watch project)"
MAX_PER_QUERY = 30
MAX_AGE_DAYS = 30

QUERIES = [
    ("PT", 'PC gaming RTX 5070 (promoção OR desconto OR preço) when:30d'),
    ("PT", 'computador gaming RTX 5070 (promoção OR desconto OR preço) when:30d'),
    ("PT", 'PC gaming RTX 5060 Ti 16GB (promoção OR desconto OR preço) when:30d'),
    ("PT", 'computador gaming RTX 5080 (promoção OR desconto OR preço) when:30d'),
    ("PT", 'site:globaldata.pt (gaming OR gamer) (RTX 5070 OR RTX 5080) when:30d'),
    ("PT", 'site:pcdiga.com (gaming OR gamer) (RTX 5070 OR RTX 5080) when:30d'),
    ("PT", 'site:worten.pt computador gaming RTX desconto when:30d'),
    ("PT", 'site:fnac.pt PC gaming RTX promoção when:30d'),
    ("ES", 'PC gaming RTX 5070 (oferta OR descuento OR precio) when:30d'),
    ("ES", 'ordenador gaming RTX 5070 (oferta OR descuento OR precio) when:30d'),
    ("ES", 'PC gaming RTX 5060 Ti 16GB (oferta OR descuento OR precio) when:30d'),
    ("ES", 'site:pccomponentes.com PC gaming RTX (oferta OR descuento) when:30d'),
    ("ES", 'site:mediamarkt.es ordenador gaming RTX oferta when:30d'),
    ("ES", 'site:coolmod.com PC gaming RTX oferta when:30d'),
    ("ES", 'site:neobyte.es ordenador gaming RTX oferta when:30d'),
]

PRODUCT_TERMS = (
    "pc gaming", "computador gaming", "computador gamer", "computador de gaming",
    "computador sobremesa", "pc sobremesa", "ordenador gaming", "ordenador sobremesa",
    "desktop gaming", "gaming pc", "king mod",
)
GPU_TERMS = ("rtx 5070", "rtx 5060", "rtx 5080", "rtx 5090", "rtx 5070 ti",
             "rtx 5060 ti", "rtx 5080 ti", "rtx 5090")
PROMO_TERMS = ("promoção", "promocao", "desconto", "oferta", "saldos", "campanha",
               "cupão", "cupom", "voucher", "rebaixa", "rebaja", "descuento",
               "oferta", "precio", "preço", "€", "eur")
NEWS_ONLY_TERMS = ("driver", "benchmark", "review", "análise", "analise", "rumor",
                   "rumour", "lançamento", "lancamento", "chega esta semana",
                   "vai ser um ano", "notícia", "noticia", "trailer", "jogo grátis",
                   "jogo gratis", "bundle game", "próxima geração", "proxima geracao")

def clean_text(value):
    value = re.sub(r"<[^>]+>", " ", value or "")
    value = re.sub(r"&nbsp;", " ", value, flags=re.I)
    value = re.sub(r"\s+", " ", value)
    return value.strip()

def make_feed_url(query, market):
    if market == "ES":
        params = {"q": query, "hl": "es", "gl": "ES", "ceid": "ES:es"}
    else:
        params = {"q": query, "hl": "pt-PT", "gl": "PT", "ceid": "PT:pt"}
    return "https://news.google.com/rss/search?" + urllib.parse.urlencode(params)

def fetch_feed(url):
    request = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
    })
    with urllib.request.urlopen(request, timeout=25) as response:
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status}")
        return response.read()

def parse_date(value):
    if not value:
        return None
    try:
        dt = parsedate_to_datetime(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None

def classify(title, description, pub_date):
    combined = (title + " " + description).lower()
    has_product = any(term in combined for term in PRODUCT_TERMS)
    has_gpu = any(term in combined for term in GPU_TERMS)
    has_promo = any(term in combined for term in PROMO_TERMS)
    news_only = any(term in combined for term in NEWS_ONLY_TERMS)

    # Pontuação simples e explicável: não equivale a confirmação comercial.
    score = 0
    if has_product:
        score += 4
    if has_gpu:
        score += 3
    if has_promo:
        score += 3
    if not news_only:
        score += 1
    if pub_date:
        age = (datetime.now(timezone.utc) - pub_date).days
        if age <= 7:
            score += 2
        elif age <= MAX_AGE_DAYS:
            score += 1

    if has_product and has_gpu and has_promo and not news_only:
        category = "possivel_promocao"
    elif has_product and has_gpu and not news_only:
        category = "computador_ou_produto_a_verificar"
    elif has_product or has_gpu:
        category = "rever_relevancia"
    else:
        category = "provavelmente_irrelevante"

    return category, score, has_product, has_gpu, has_promo

def parse_feed(xml_bytes, market, query):
    root = ET.fromstring(xml_bytes)
    items = []
    cutoff = datetime.now(timezone.utc) - timedelta(days=MAX_AGE_DAYS)
    for item in root.findall(".//item")[:MAX_PER_QUERY]:
        title = clean_text(item.findtext("title"))
        link = (item.findtext("link") or "").strip()
        description = clean_text(item.findtext("description"))
        pub_date_raw = (item.findtext("pubDate") or "").strip()
        pub_date = parse_date(pub_date_raw)
        source_node = item.find("source")
        publisher = clean_text(source_node.text if source_node is not None else "")
        if not title or not link:
            continue
        if not pub_date or pub_date < cutoff:
            continue
        category, score, has_product, has_gpu, has_promo = classify(title, description, pub_date)
        if category == "provavelmente_irrelevante":
            continue
        items.append({
            "mercado": market,
            "consulta": query,
            "titulo": title,
            "publicador": publisher or None,
            "url": link,
            "data_publicacao": pub_date.isoformat(),
            "idade_dias": max(0, (datetime.now(timezone.utc) - pub_date).days),
            "resumo": description[:600] or None,
            "classificacao": category,
            "pontuacao_relevancia": score,
            "sinais": {
                "computador_completo_mencionado": has_product,
                "grafica_rtx_mencionada": has_gpu,
                "promocao_ou_preco_mencionado": has_promo,
            },
            "preco_indicado_eur": None,
            "preco_verificado": False,
            "stock_verificado": False,
            "estado": "pista_nao_verificada",
            "fonte": "Google News RSS",
        })
    return items

def main():
    all_items, errors = [], []
    successful_queries = 0

    for market, query in QUERIES:
        try:
            results = parse_feed(fetch_feed(make_feed_url(query, market)), market, query)
            successful_queries += 1
            all_items.extend(results)
            print(f"[OK] {market} | {query} | {len(results)} pistas recentes e filtradas")
        except Exception as exc:
            errors.append({"mercado": market, "consulta": query, "erro": str(exc)})
            print(f"[ERRO] {market} | {query} | {exc}")
        time.sleep(1.0)

    unique, seen = [], set()
    for item in all_items:
        key = item["url"].split("&ved=")[0]
        if key not in seen:
            seen.add(key)
            unique.append(item)

    unique.sort(key=lambda x: (x["pontuacao_relevancia"], x["data_publicacao"]), reverse=True)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "versao": VERSION,
        "atualizado_em_utc": datetime.now(timezone.utc).isoformat(),
        "fonte": "Google News RSS (pistas públicas; não é um catálogo oficial de lojas)",
        "idade_maxima_dias": MAX_AGE_DAYS,
        "consultas_planeadas": len(QUERIES),
        "consultas_concluidas": successful_queries,
        "consultas_com_erro": len(errors),
        "total_pistas": len(unique),
        "contagem_por_classificacao": {
            name: sum(1 for x in unique if x["classificacao"] == name)
            for name in ("possivel_promocao", "computador_ou_produto_a_verificar", "rever_relevancia")
        },
        "aviso": (
            "A classificação é automática e serve apenas para ordenar pistas. "
            "Não confirma preço, desconto real, disponibilidade, vendedor, portes, "
            "cupões ou condições. Abrir o link e confirmar tudo na loja."
        ),
        "erros": errors,
        "ofertas": unique,
    }
    OUTPUT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"PromoPC 4K v{VERSION}")
    print(f"Consultas concluídas: {successful_queries}/{len(QUERIES)}")
    print(f"Consultas com erro: {len(errors)}")
    print(f"Pistas recentes e filtradas: {len(unique)}")
    print(f"Resultados: {OUTPUT.as_posix()}")
    if successful_queries == 0:
        raise SystemExit("Todas as consultas falharam; verificar os erros acima.")

if __name__ == "__main__":
    main()
