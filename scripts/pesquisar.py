#!/usr/bin/env python3
# PromoPC 4K - comparador portugues + validacao de computadores gaming
# Versao 0.8.2
# Fonte principal: Compensa (precos totais, lojas, portes e historico quando disponivel).
# Fonte secundaria: Bing RSS. Nao publica produtos sem identificar uma GPU dedicada.
import html, json, re, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from datetime import datetime, timezone
from pathlib import Path

VERSION = "0.8.2"
MAX_PRICE = 1400.0
MAX_PRODUCTS = 100
OUTPUT = Path("dados/ofertas.json")
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"
COMPENSA_CATEGORIES = ["https://compensa.com.pt/c/computadores"] + [f"https://compensa.com.pt/c/computadores?pagina={n}" for n in range(2,9)]
SEARCH_QUERIES = [
    'site:compensa.com.pt/p/ computador torre RTX 5070',
    'site:compensa.com.pt/p/ computador torre RTX 5060 Ti',
    'site:compensa.com.pt/p/ computador torre RX 9070',
    'site:compensa.com.pt/p/ computador gaming RTX Portugal',
    'site:pccomponentes.pt/desktops-pcs RTX 5070',
    'site:pcdiga.com computador desktop gaming RTX 5070',
    'site:globaldata.pt computador gaming RTX desktop',
]
GPU_PATTERNS = [
    ("RTX 5090",32,10),("RTX 5080",16,9),("RTX 5070 Ti",16,8),("RTX 5070",12,7),
    ("RTX 5060 Ti",None,5),("RTX 5060",8,3),("RTX 4090",24,10),("RTX 4080 SUPER",16,9),
    ("RTX 4080",16,9),("RTX 4070 Ti SUPER",16,8),("RTX 4070 Ti",12,7),
    ("RTX 4070 SUPER",12,7),("RTX 4070",12,6),("RX 9070 XT",16,8),("RX 9070",16,7),
    ("RX 9060 XT",None,5),("RX 7900 XTX",24,9),("RX 7900 XT",20,8),
    ("RX 7800 XT",16,6),("RX 7700 XT",12,5),("RX 7600 XT",16,4),
    ("RTX 3090",24,7),("RTX 3080",10,6),("RTX 3070",8,4)
]

def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", " ", s or ""))).strip()

def fetch(url, timeout=20):
    req=urllib.request.Request(url,headers={"User-Agent":UA,"Accept-Language":"pt-PT,pt;q=0.9,en;q=0.7"})
    with urllib.request.urlopen(req,timeout=timeout) as r:
        return r.geturl(),r.read(5_000_000).decode(r.headers.get_content_charset() or "utf-8","replace")

class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(); self.links=[]; self.text=[]
        self.href=None; self.anchor=[]
    def handle_starttag(self,tag,attrs):
        if tag=="a":
            self.href=dict(attrs).get("href"); self.anchor=[]
    def handle_data(self,data):
        self.text.append(data)
        if self.href is not None: self.anchor.append(data)
    def handle_endtag(self,tag):
        if tag=="a" and self.href is not None:
            self.links.append((self.href,clean(" ".join(self.anchor))))
            self.href=None; self.anchor=[]

def gpu_detect(text):
    u=(text or "").upper().replace("GEFORCE ","")
    for model,vram,tier in GPU_PATTERNS:
        if model.upper() in u:
            if model.upper()=="RTX 5060 TI":
                m=re.search(r"RTX\s*5060\s*TI\D{0,10}(8|16)\s*GB",u); vram=int(m.group(1)) if m else None
            if model.upper()=="RX 9060 XT":
                m=re.search(r"RX\s*9060\s*XT\D{0,10}(8|16)\s*GB",u); vram=int(m.group(1)) if m else None
            return model,vram,tier
    return None,None,None

def euro(s):
    if not s: return None
    s=str(s).replace("€","").replace("\xa0","").replace(" ","")
    if not re.fullmatch(r"[0-9][0-9.,]*",s): return None
    if "," in s and "." in s:
        s=s.replace(".","").replace(",",".") if s.rfind(",")>s.rfind(".") else s.replace(",","")
    elif "," in s:
        p=s.split(","); s=("".join(p[:-1])+"."+p[-1]) if len(p[-1]) in (1,2) else "".join(p)
    elif "." in s and len(s.split(".")[-1])==3: s=s.replace(".","")
    try:
        n=float(s); return round(n,2) if 100 <= n <= 20000 else None
    except: return None

def discover_compensa():
    found={}
    for category in COMPENSA_CATEGORIES:
        try:
            final,page=fetch(category)
            p=PageParser(); p.feed(page)
            for href,title in p.links:
                full=urllib.parse.urljoin(final,href)
                if "/p/" in urllib.parse.urlparse(full).path and title:
                    model,_,_=gpu_detect(title)
                    if model: found[full.split("?")[0]]=(full,title,"compensa")
            print("Compensa página",category.split("pagina=")[-1] if "pagina=" in category else "1",
                  "- candidatos acumulados:",len(found))
        except Exception as e:
            print("Compensa categoria falhou:",category,str(e)[:140])
        time.sleep(0.25)
    return found

def discover_bing():
    found={}
    for q in SEARCH_QUERIES:
        url="https://www.bing.com/search?"+urllib.parse.urlencode({"q":q,"format":"rss","count":"30","setlang":"pt-PT"})
        try:
            req=urllib.request.Request(url,headers={"User-Agent":UA})
            with urllib.request.urlopen(req,timeout=18) as r: root=ET.fromstring(r.read())
            for item in root.findall(".//item"):
                link=item.findtext("link",""); title=clean(item.findtext("title",""))
                if "compensa.com.pt/p/" in link or any(d in link for d in ("pcdiga.com","pccomponentes.pt","globaldata.pt")):
                    if gpu_detect(title)[0]: found[link.split("?")[0]]=(link,title,"bing")
        except Exception as e: print("Bing falhou:",str(e)[:100])
        time.sleep(0.35)
    return found

def parse_product(url,title,source):
    final,page=fetch(url)
    p=PageParser(); p.feed(page)
    txt=clean(" ".join(p.text))
    alltext=(title+" "+txt)
    gpu,vram,tier=gpu_detect(alltext)
    if not gpu: return None
    # Keep only tower/desktop PCs, not laptops, all-in-ones or graphics cards.
    tower=bool(re.search(r"\b(Torre|Tower|Desktop|Computador de secret[aá]ria)\b",alltext,re.I))
    if not tower: return None
    # Compensa product pages explicitly label the best total price including shipping.
    price=None
    m=re.search(r"(?:Melhor preço total, com portes|desde)\s*([0-9][0-9.]*,[0-9]{2})\s*€",txt,re.I)
    if m: price=euro(m.group(1))
    if price is None:
        m=re.search(r"([0-9][0-9.]*,[0-9]{2})\s*€\s*(?:com portes|na\s+[A-Z])",txt,re.I)
        if m: price=euro(m.group(1))
    # Vendor links are taken from the comparator's own offer rows.
    stores=[]
    # Compensa links use /ir/ redirects; the shop name is printed in the same offer row.
    for match in re.finditer(r"""<a[^>]+href=["']([^"']*/ir/[^"']*)["'][^>]*>(.*?)</a>""",page,re.I|re.S):
        direct=urllib.parse.urljoin(final,html.unescape(match.group(1)))
        before=clean(page[max(0,match.start()-650):match.start()])
        names=re.findall(r"(PCDiga|Worten|Globaldata|Chip7|Chiptec|Tek4life|Novo Atalho|FNAC|Amazon|PcComponentes)",before,re.I)
        shop=names[-1] if names else "Loja no Compensa"
        if direct.startswith("http") and direct not in [x["url"] for x in stores]:
            stores.append({"loja":shop,"url":direct})
    if not stores:
        for href,label in p.links:
            if re.search(r"(PCDiga|Worten|Globaldata|Chip7|Chiptec|Tek4life|Novo Atalho|FNAC|Amazon|PcComponentes)",label,re.I):
                direct=urllib.parse.urljoin(final,href)
                if direct.startswith("http") and direct not in [x["url"] for x in stores]:
                    stores.append({"loja":clean(label)[:80],"url":direct})
    # Best store and stock status.
    seller=None
    m=re.search(r"\bna\s+([A-ZÁÉÍÓÚ][A-Za-zÁÉÍÓÚáéíóú0-9 ._-]{1,35})\s*[·|]",txt)
    if m: seller=m.group(1).strip()
    if stores and stores[0]["loja"] == "Loja no Compensa":
        stores[0]["loja"] = seller or "Loja indicada pelo comparador"
    stock=True if re.search(r"\bEm stock\b",txt,re.I) else (False if re.search(r"\bEsgotado\b|\bSem stock\b",txt,re.I) else None)
    # O objetivo é 4K AAA: RTX 5060/5060 Ti e placas inferiores não entram na lista principal.
    adequate_4k = bool(tier is not None and tier >= 8)
    quality_4k = ("4K forte" if tier is not None and tier >= 8 else
                  "4K com ajustes/upscaling" if adequate_4k else
                  "Abaixo do objetivo 4K AAA")
    # Price history shown by Compensa, if present.
    avg=minimum=None
    m=re.search(r"Média 90 dias\s*([0-9][0-9.]*,[0-9]{2})\s*€?",txt,re.I)
    if m: avg=euro(m.group(1))
    m=re.search(r"Mínimo\s+\d+\s+dias\s*[:：]?\s*([0-9][0-9.]*,[0-9]{2})\s*€?",txt,re.I)
    if m: minimum=euro(m.group(1))
    price_tag="sem_classificacao"
    tag_text=title+" "+txt
    if re.search(r"Preço mínimo histórico|Mínimo histórico|Novo mínimo",tag_text,re.I):
        price_tag="minimo_historico"
    elif re.search(r"\bBom preço\b",tag_text,re.I):
        price_tag="bom_preco_compensa"
    elif re.search(r"Acima do habitual",tag_text,re.I):
        price_tag="acima_do_habitual"
    elif re.search(r"Preço habitual",tag_text,re.I):
        price_tag="preco_habitual"
    elif price is not None and avg is not None and price <= avg*0.95:
        price_tag="possivel_bom_preco"
    name=None
    for tag in re.findall(r"<title[^>]*>(.*?)</title>",page,re.I|re.S):
        name=clean(tag); break
    if not name: name=title
    if price is not None and price<=MAX_PRICE and stock is True:
        classification="preco_e_stock_confirmados"
    elif price is not None and price>MAX_PRICE:
        classification="acima_do_orcamento"
    elif price is not None:
        classification="preco_confirmado_stock_por_verificar"
    else:
        classification="produto_sem_preco_confirmado"
    direct=stores[0]["url"] if stores else final
    pending=[]
    if price is None: pending.append("preço total atual")
    if stock is None: pending.append("stock")
    if not stores: pending.append("ligação direta da loja")
    pending.append("confirmar configuração e portes no checkout da loja")
    return {
        "classificacao":classification,
        "titulo":name[:240],"resumo":title[:700],
        "url_origem":final,"url_produto_direto":direct,"url_comparador":final,
        "dominio_origem":"compensa.com.pt" if "compensa.com.pt" in final else urllib.parse.urlparse(final).hostname,
        "preco_mencionado_eur":price,"preco_confirmado":price is not None,
        "preco_com_portes_eur":price,"moeda_preco":"EUR" if price is not None else None,
        "fonte_preco":"Compensa - preço total apresentado com portes" if price is not None else None,
        "stock_confirmado":stock is not None,"em_stock":stock,
        "vendedor":seller,"vendedor_confirmado":bool(seller),
        "ofertas_lojas":stores,"gpu":gpu,"vram_gb":vram,"nivel_4k_orientativo":tier,
        "adequado_4k":adequate_4k,"avaliacao_4k":quality_4k,
        "media_90_dias_eur":avg,"minimo_historico_disponivel_eur":minimum,
        "classificacao_preco":price_tag,
        "alerta_recomendado":bool(adequate_4k and price is not None and price<=MAX_PRICE and stock is True and price_tag in ("minimo_historico","bom_preco_compensa","possivel_bom_preco")),
        "idade_dias":0,"fonte_descoberta":source,
        "validacao_pendente":pending
    }

def main():
    candidates=discover_compensa()
    secondary=discover_bing()
    for k,v in secondary.items(): candidates.setdefault(k,v)
    print("Total de candidatos:",len(candidates))
    detected=[]; errors=0
    for url,(u,title,source) in list(candidates.items())[:MAX_PRODUCTS]:
        try:
            item=parse_product(u,title,source)
            if item: detected.append(item)
        except Exception as e:
            errors+=1; print("Falha ao validar",u,str(e)[:140])
        time.sleep(0.25)
    # A app recebe apenas torres com GPU minimamente adequada ao objetivo 4K.
    # Os restantes modelos continuam contabilizados, mas não são apresentados como opções 4K.
    results=[x for x in detected if x.get("adequado_4k")]
    results.sort(key=lambda x:(
        x["classificacao"]=="preco_e_stock_confirmados",
        x.get("alerta_recomendado",False),
        x.get("preco_com_portes_eur") is not None and x["preco_com_portes_eur"]<=MAX_PRICE,
        x.get("nivel_4k_orientativo",0)),reverse=True)
    counts={}
    for r in results: counts[r["classificacao"]]=counts.get(r["classificacao"],0)+1
    now=datetime.now(timezone.utc)
    out={
        "versao":VERSION,"atualizado_em_utc":now.isoformat(),
        "fonte":"Compensa (preço total/portes/stock/histórico) + Bing RSS secundário",
        "idade_maxima_dias":21,"orcamento_maximo_eur":MAX_PRICE,
        "consultas_planeadas":len(SEARCH_QUERIES),"consultas_concluidas":len(SEARCH_QUERIES),
        "paginas_produto_encontradas":len(candidates),"paginas_loja_analisadas":len(detected),
        "total_computadores_detetados":len(detected),
        "excluidos_por_criterio_4k":len(detected)-len(results),
        "total_pistas":len(results),"contagem_por_classificacao":counts,
        "criterio_4k":"A lista principal inclui apenas GPUs com nivel_4k_orientativo >= 8 (exclui RTX 5060/5060 Ti e inferiores).",
        "erros":errors,
        "nota":"Compensa agrega preços e portes de lojas portuguesas. A lista principal exclui PCs que não cumprem o patamar mínimo definido para jogos AAA em 4K. Preço habitual não é promoção; alertas só para preço historicamente baixo/bom preço, com preço dentro do orçamento e stock indicado. Confirmar sempre no checkout da loja.",
        "ofertas":results
    }
    OUTPUT.parent.mkdir(parents=True,exist_ok=True)
    OUTPUT.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding="utf-8")
    print("PromoPC",VERSION,"produtos:",len(results),"classificações:",counts,"erros:",errors)

if __name__=="__main__": main()
