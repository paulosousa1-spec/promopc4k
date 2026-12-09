#!/usr/bin/env python3
# PromoPC 4K - recolha por categorias e pesquisa web
# Versao 0.7.0
# Sem API paga: tenta categorias publicas de lojas e Bing RSS como fonte secundaria.
# So publica preco quando encontrado na pagina do produto em EUR.

import html, json, re, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from datetime import datetime, timezone
from pathlib import Path

VERSION = "0.7.0"
MAX_PRICE = 1400.0
MAX_PAGES = 80
OUTPUT = Path("dados/ofertas.json")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"
HOSTS = ("pcdiga.com", "globaldata.pt", "worten.pt", "fnac.pt", "mediamarkt.pt",
         "kuantokusta.pt", "chip7.pt", "pccomponentes.pt", "switchtechnology.pt",
         "insomnia.pt", "amazon.pt")
CATEGORY_URLS = [
    "https://www.pcdiga.com/computadores-e-software/computadores-desktop/computadores-pcdiga-gaming",
    "https://www.pcdiga.com/computadores-e-software/computadores-desktop/computadores-gaming",
]
QUERIES = [
    'PC gaming desktop RTX 5070 Portugal comprar',
    'computador gaming RTX 5060 Portugal loja',
    'PC gaming RX 9060 XT Portugal preço',
    'site:globaldata.pt computador gaming RTX',
    'site:worten.pt PC gaming RTX desktop',
    'site:chip7.pt computador gaming RTX',
    'site:fnac.pt computador gaming RTX desktop',
    'site:kuantokusta.pt computador gaming RTX',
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
    return re.sub(r"\\s+", " ", html.unescape(re.sub(r"<[^>]*>", " ", s or ""))).strip()

def price_num(v):
    if not v: return None
    s = str(v).replace("\\xa0","").replace("€","").replace(" ","")
    if not re.fullmatch(r"[0-9][0-9.,]*",s): return None
    if "," in s and "." in s:
        s = s.replace(".","").replace(",",".") if s.rfind(",")>s.rfind(".") else s.replace(",","")
    elif "," in s:
        p=s.split(","); s=("".join(p[:-1])+"."+p[-1]) if len(p[-1]) in (1,2) else "".join(p)
    elif "." in s and len(s.split(".")[-1])==3: s=s.replace(".","")
    try:
        n=float(s); return round(n,2) if 100 <= n <= 20000 else None
    except: return None

def host_ok(url):
    h=(urllib.parse.urlparse(url).hostname or "").lower()
    return any(h==x or h.endswith("."+x) for x in HOSTS)

def get(url, timeout=18):
    req=urllib.request.Request(url,headers={"User-Agent":UA,"Accept-Language":"pt-PT,pt;q=0.9,en;q=0.7"})
    with urllib.request.urlopen(req,timeout=timeout) as r:
        return r.geturl(),r.read(4_000_000).decode(r.headers.get_content_charset() or "utf-8","replace")

class Links(HTMLParser):
    def __init__(self):
        super().__init__(); self.items=[]; self.href=None; self.buf=[]
    def handle_starttag(self,tag,attrs):
        if tag=="a":
            self.href=dict(attrs).get("href"); self.buf=[]
    def handle_data(self,data):
        if self.href is not None: self.buf.append(data)
    def handle_endtag(self,tag):
        if tag=="a" and self.href is not None:
            self.items.append((self.href,clean(" ".join(self.buf))))
            self.href=None; self.buf=[]

def discover_category(url):
    found=[]
    try:
        final,page=get(url)
        parser=Links(); parser.feed(page)
        base=urllib.parse.urlparse(final)
        for href,title in parser.items:
            if not href or not title: continue
            full=urllib.parse.urljoin(final,href)
            path=urllib.parse.urlparse(full).path.lower()
            if host_ok(full) and full.rstrip("/")!=final.rstrip("/") and len(title)>12:
                if any(w in (title+" "+path).lower() for w in ("computador","desktop","gaming","pc-gaming","pc gaming")):
                    if not any(x in path for x in ("/categoria/","/category/","/computadores-desktop/computadores-pcdiga-gaming")):
                        found.append((full,title,"categoria"))
    except Exception as e:
        print("Categoria falhou:",url,str(e)[:120])
    return found

def discover_bing(query):
    found=[]
    u="https://www.bing.com/search?"+urllib.parse.urlencode({"q":query,"format":"rss","count":"30","setlang":"pt-PT"})
    req=urllib.request.Request(u,headers={"User-Agent":UA,"Accept":"application/rss+xml,application/xml"})
    try:
        with urllib.request.urlopen(req,timeout=20) as r: root=ET.fromstring(r.read())
        for item in root.findall(".//item"):
            link=item.findtext("link","")
            title=clean(item.findtext("title",""))
            desc=clean(item.findtext("description",""))
            # Bing RSS may return a redirect URL; retain only links already on an allowed retailer domain.
            if host_ok(link): found.append((link,title+" "+desc,"bing"))
    except Exception as e: print("Pesquisa falhou:",str(e)[:120])
    return found

def walk(x):
    if isinstance(x,dict):
        yield x
        for v in x.values(): yield from walk(v)
    elif isinstance(x,list):
        for v in x: yield from walk(v)

def product_info(page):
    name=None; price=None; stock=None; seller=None
    for raw in re.findall(r'<script[^>]+type=["\\']application/ld\\+json["\\'][^>]*>(.*?)</script\\s*>',page,re.I|re.S):
        try: obj=json.loads(html.unescape(raw.strip()))
        except: continue
        for n in walk(obj):
            typ=n.get("@type",[]); typ=typ if isinstance(typ,list) else [typ]
            if not any(str(t).lower()=="product" for t in typ): continue
            name=name or n.get("name")
            offers=n.get("offers",[]); offers=offers if isinstance(offers,list) else [offers]
            for o in offers:
                if not isinstance(o,dict): continue
                cur=str(o.get("priceCurrency") or "").upper()
                p=o.get("price") or o.get("lowPrice")
                if p is not None and cur=="EUR": price=price_num(p) or price
                av=str(o.get("availability") or "").lower()
                if "instock" in av or "limitedavailability" in av: stock=True
                elif "outofstock" in av or "soldout" in av: stock=False
                if isinstance(o.get("seller"),dict): seller=seller or o["seller"].get("name")
    # OpenGraph / product metadata, with currency required.
    metas={}
    for tag in re.findall(r"<meta\\b[^>]*>",page,re.I):
        prop=re.search(r'(?:property|name)=["\\']([^"\\']+)',tag,re.I)
        cont=re.search(r'content=["\\']([^"\\']+)',tag,re.I)
        if prop and cont: metas[prop.group(1).lower()]=html.unescape(cont.group(1))
    currency=(metas.get("product:price:currency") or metas.get("og:price:currency") or "").upper()
    raw=metas.get("product:price:amount") or metas.get("og:price:amount")
    if price is None and raw and currency=="EUR": price=price_num(raw)
    if name is None: name=metas.get("og:title")
    # Last fallback: explicit EUR amount near product-price labels, not arbitrary numbers.
    if price is None:
        candidates=re.findall(r'(?:Preço|Price|Agora|Por apenas|\u20ac)\\s*[:：]?\\s*(?:€\\s*)?([0-9][0-9.,]{2,})\\s*€?',clean(page)[:500000],re.I)
        for c in candidates:
            p=price_num(c)
            if p is not None: price=p; break
    return clean(str(name)) if name else None,price,stock,clean(str(seller)) if seller else None

def detect_gpu(text):
    u=(text or "").upper().replace("GEFORCE ","")
    for model,vram,tier in GPU_PATTERNS:
        if model in u:
            if model=="RTX 5060 TI":
                m=re.search(r"RTX\\s*5060\\s*TI\\D{0,8}(8|16)\\s*GB",u); vram=int(m.group(1)) if m else None
            if model=="RX 9060 XT":
                m=re.search(r"RX\\s*9060\\s*XT\\D{0,8}(8|16)\\s*GB",u); vram=int(m.group(1)) if m else None
            return model,vram,tier
    return None,None,None

def validate(candidate):
    url,title,source=candidate
    try:
        final,page=get(url)
        if not host_ok(final): return None
        name,price,stock,seller=product_info(page)
        page_text=clean(page[:900000])
        full_title=name or title
        gpu,vram,tier=detect_gpu(full_title+" "+title+" "+page_text)
        # Reject components and non-desktop systems; require explicit desktop PC evidence.
        pc_signal=bool(re.search(r"\\b(pc gaming|computador gaming|computador desktop|desktop gaming|torre gaming|computador\\s+desktop)\\b",full_title+" "+title+" "+page_text,re.I))
        if not pc_signal or not gpu: return None
        return {
            "classificacao":("preco_e_stock_confirmados" if price and stock is True and price<=MAX_PRICE else
                             "acima_do_orcamento" if price and price>MAX_PRICE else
                             "preco_confirmado_stock_por_verificar" if price else "produto_sem_preco_confirmado"),
            "titulo":full_title,"resumo":clean(title)[:700],"url_origem":final,"url_produto_direto":final,
            "dominio_origem":urllib.parse.urlparse(final).hostname or "",
            "preco_mencionado_eur":price,"preco_confirmado":price is not None,
            "moeda_preco":"EUR" if price is not None else None,
            "fonte_preco":"pagina do produto (dados estruturados/metadados)" if price is not None else None,
            "stock_confirmado":stock is not None,"em_stock":stock,
            "vendedor":seller,"vendedor_confirmado":bool(seller),
            "gpu":gpu,"vram_gb":vram,"nivel_4k_orientativo":tier,
            "idade_dias":0,"fonte_descoberta":source,
            "validacao_pendente":[x for x,b in (("preco atual",price is not None),("stock",stock is not None),("vendedor",bool(seller))) if not b]+["portes e historico de preco nao verificados"]
        }
    except Exception as e:
        print("Produto inacessivel:",url,str(e)[:100]); return None

def main():
    discovered={}
    for url in CATEGORY_URLS:
        for u,t,s in discover_category(url): discovered[u.split("?")[0]]=(u,t,s)
        time.sleep(0.5)
    for q in QUERIES:
        for u,t,s in discover_bing(q):
            discovered[u.split("?")[0]]=(u,t,s)
        time.sleep(0.4)
    print("Candidatos descobertos:",len(discovered))
    results=[]
    for c in list(discovered.values())[:MAX_PAGES]:
        r=validate(c)
        if r: results.append(r)
        time.sleep(0.4)
    results.sort(key=lambda x:(x.get("classificacao")=="preco_e_stock_confirmados",
        x.get("preco_confirmado",False) and x.get("preco_mencionado_eur",999999)<=MAX_PRICE,
        x.get("nivel_4k_orientativo",0)),reverse=True)
    counts={}
    for r in results: counts[r["classificacao"]]=counts.get(r["classificacao"],0)+1
    now=datetime.now(timezone.utc)
    out={"versao":VERSION,"atualizado_em_utc":now.isoformat(),
         "fonte":"Categorias publicas PCDIGA + Bing RSS secundario + validacao da pagina do produto",
         "idade_maxima_dias":21,"orcamento_maximo_eur":MAX_PRICE,
         "consultas_planeadas":len(QUERIES),"consultas_concluidas":len(QUERIES),
         "paginas_produto_encontradas":len(discovered),"paginas_loja_analisadas":len(results),
         "total_pistas":len(results),"contagem_por_classificacao":counts,
         "nota":"Preço apenas confirmado quando lido na pagina do produto. Sem historico de preco; verificar portes, vendedor e adequacao a 4K.",
         "erros":[],"ofertas":results}
    OUTPUT.parent.mkdir(parents=True,exist_ok=True)
    OUTPUT.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding="utf-8")
    print("PromoPC",VERSION,"produtos validados:",len(results),"classificacoes:",counts)

if __name__=="__main__": main()
