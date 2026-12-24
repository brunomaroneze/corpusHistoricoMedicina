"""
Bluteau: separa, no bluteauintegral.txt, os acréscimos do Supplemento (vols. 9-10, 1727-1728)
que o Corpus Lexicográfico do Português fundiu nos verbetes dos vols. 1-8 (1712-1721).

No TXT, os verbetes novos do Supplemento são linhas iniciadas por "*". Mas, quando o verbete já
existia no Vocabulario, o texto do Supplemento foi colado no fim da linha do verbete, sem marca
(muitas vezes começa por "Vid. tom. 2. do Vocabulario."). Sem separá-los, os XML dos vols. 1-8
atribuiriam a 1712-1721 textos de 1727-1728.

Método: o TXT de cada volume é alinhado ao OCR do próprio volume, e o TXT inteiro, ao OCR do
Supplemento (trigramas em comum, na maior cadeia em ordem crescente). Em cada linha, procura-se
o ponto a partir do qual as palavras aparecem no Supplemento, e não no volume; o corte é então
levado ao fim de frase mais compatível. As linhas curtas demais para o alinhamento, mas com a
fórmula "tom. N. do Vocabulario", são cortadas antes da fórmula.

Saída: obras/bluteau_suplemento_fundido.csv (linha do TXT, deslocamento do corte, verbete, n.º de
palavras do acréscimo, acertos em cada OCR, método e confiança). desloc = 0: a linha inteira é do
Supplemento. Os cortes de confiança "baixa" devem ser conferidos nas imagens.

Uso: python scripts/bluteau_separar_suplemento.py
(o OCR dos dez volumes é baixado para obras/bluteau_ia/ na primeira vez)

O TXT foi retirado do repositório em 24/12/2026, depois de conferido que todo o seu texto está em
obras/bluteau01.xml a bluteau10.xml. Para rodar este script, recupere-o do histórico do Git:
  git show 65152a2:obras/bluteauintegral.txt > obras/bluteauintegral.txt
"""
import bisect
import csv
import json
import re
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

from bluteau_mapa_paginas import OBRAS, baixar, ler, tokens_ocr, tokens_txt

SAIDA = OBRAS / "bluteau_suplemento_fundido.csv"
LIXO = range(3201, 3213)  # navegação do site do CLP
# volume: (primeira linha do TXT, última, primeira folha do dicionário, última)
VOLUMES = {1: (1, 4349, 118, 777), 2: (4350, 10150, 8, 869), 3: (10151, 15502, 6, 732),
           4: (15503, 20084, 16, 752), 5: (20085, 23980, 34, 809), 6: (23981, 27797, 12, 850),
           7: (27798, 32346, 8, 831), 8: (32347, 35780, 14, 665),
           9: (1, 21244, 134, 701), 10: (21245, 35780, 8, 331)}
FORMULA = re.compile(r"(?:Vide?\.? (?:no )?)?(?:\btom[.o]*\s?(?:\d|[IVX]+)[.º]* do Vocab"
                     r"|\b(?:\d|[IVX]+)[.º]* tom[.o]* do Vocab)", re.I)
CORTE = re.compile(r"(?<=[.?!§}])\)?\s*(?=[^\s.,;:)}\da-zà-ÿ])")


def cadeia(vol, T, folhas):
    """Tokens do TXT que têm par no OCR do volume, na maior cadeia crescente de trigramas."""
    ocr = ler(baixar(vol, "_hocr_searchtext.txt.gz"))
    indice = json.loads(ler(baixar(vol, "_hocr_pageindex.json.gz")))
    onde = defaultdict(list)
    for i in range(len(T) - 2):
        onde[(T[i], T[i + 1], T[i + 2])].append(i)
    cand = []
    for f in range(folhas[0], min(folhas[1], len(indice) - 1) + 1):
        O = tokens_ocr(ocr[indice[f][0]:indice[f][1]])
        for i in range(len(O) - 2):
            p = onde.get((O[i], O[i + 1], O[i + 2]), ())
            if len(p) <= 4:
                cand.extend(reversed(p))
    pontas, indices, ant = [], [], []
    for k, p in enumerate(cand):
        j = bisect.bisect_left(pontas, p)
        if j == len(pontas):
            pontas.append(p); indices.append(k)
        else:
            pontas[j] = p; indices[j] = k
        ant.append(indices[j - 1] if j else -1)
    marca = [0] * len(T)
    k = indices[-1]
    while k >= 0:
        for q in range(cand[k], cand[k] + 3):
            marca[q] = 1
        k = ant[k]
    return marca


def alinhar(vol):
    ini, fim, f0, f1 = VOLUMES[vol]
    todas = (OBRAS / "bluteauintegral.txt").read_text(encoding="utf-8").splitlines()
    sel = [(n, l) for n, l in enumerate(todas[ini - 1:fim], ini) if l.strip() and n not in LIXO
           and (vol >= 9 or not l.lstrip().startswith("*"))]
    T, P = tokens_txt([l for _, l in sel], [n for n, _ in sel])
    marca = cadeia(vol, T, (f0, f1))
    return {p: m for p, m in zip(P, marca) if not todas[p[0] - 1].lstrip().startswith("*")}


def cortes_possiveis(linha):
    """Fins de frase fora de chaves (mais o início da linha)."""
    res = {0}
    for m in CORTE.finditer(linha):
        antes = linha[:m.end()]
        if antes.count("{") <= antes.count("}"):
            res.add(m.end())
    return sorted(res | formulas_da_linha(linha))


def formulas_da_linha(linha):
    """Início da frase em que está cada "Vid. tom. N. do Vocabulario" ("Vid. Lustro, tomo 5. do
    Vocabulario"), se a fórmula estiver perto do início da frase; senão, a própria fórmula."""
    res = set()
    for m in FORMULA.finditer(linha):
        ini = m.start()
        if not m.group().lower().startswith("vid"):
            vid = linha.rfind("Vid.", max(0, ini - 40), ini)
            frase = max([c.end() for c in CORTE.finditer(linha, 0, ini + 1)] or [0])
            ini = vid if vid >= 0 else frase if 0 < frase and ini - frase <= 40 else ini
        res.add(ini)
    return res


def separar(linha, toks):
    """toks: [(deslocamento, no OCR do volume, no OCR do Supplemento)]. Devolve (desloc, ...)"""
    # ganho de pôr o corte antes do token i = acertos do volume antes - depois + Supplemento depois - antes
    peso = [m - s for _, m, s in toks]
    total = sum(peso)
    formulas = formulas_da_linha(linha)
    melhor = None
    acum, i = 0, 0
    for d in cortes_possiveis(linha):
        while i < len(toks) and toks[i][0] < d:
            acum += peso[i]; i += 1
        depois = toks[i:]
        if not depois:
            continue
        # palavras sem par em nenhum OCR pesam pouco, a favor do volume principal
        nota = acum - (total - acum) + 0.05 * i + (4 if d in formulas else 0)
        if melhor is None or nota > melhor[0]:
            m1, s1 = sum(t[1] for t in depois), sum(t[2] for t in depois)
            melhor = (nota, d, len(depois), m1, s1, sum(t[2] - t[1] for t in toks[:i]))
    if melhor is None:
        return None
    nota, d, n, m1, s1, erro = melhor
    if s1 - m1 >= 6 and nota > total + 6:
        alta = s1 >= 0.5 * n and m1 <= 0.1 * n and (d > 0 or n >= 20)
        return d, n, m1, s1, "alinhamento", "alta" if alta else "baixa"
    if formulas:
        d = min(formulas)
        depois = [t for t in toks if t[0] >= d]
        m1, s1 = sum(t[1] for t in depois), sum(t[2] for t in depois)
        if depois and m1 <= max(3, 0.3 * len(depois)):
            return d, len(depois), m1, s1, "fórmula", "alta" if m1 == 0 else "baixa"
    return None


def ler_separacao(caminho):
    if not caminho:
        return {}
    with open(caminho, encoding="utf-8") as f:
        return {int(r["linha"]): int(r["desloc"]) for r in csv.DictReader(f)}


def linhas_do_volume(todas, ini, fim, suplemento=False, separacao=None, excluir=()):
    """{n.º da linha: texto} do volume. Com a separação, os vols. 1-8 perdem os acréscimos do
    Supplemento, e os vols. 9-10 recebem, além das linhas com "*" (sem o asterisco), só esses
    acréscimos. Os deslocamentos usados pelos outros scripts são relativos a esse texto."""
    separacao = separacao or {}
    res = {}
    for n in range(ini, fim + 1):
        l = todas[n - 1].rstrip()
        if not l.strip() or n in excluir:
            continue
        if l.lstrip().startswith("*"):
            if suplemento:
                res[n] = re.sub(r"^\s*\*\s*", "", l)
        elif suplemento:
            if n in separacao:
                res[n] = l[separacao[n]:].strip()
        else:
            l = l[:separacao[n]].rstrip() if n in separacao else l
            if l.strip():
                res[n] = l
    return res


def main():
    todas = (OBRAS / "bluteauintegral.txt").read_text(encoding="utf-8").splitlines()
    with ProcessPoolExecutor(max_workers=5) as ex:
        mapas = dict(zip(VOLUMES, ex.map(alinhar, VOLUMES)))
    supl = mapas[9] | mapas[10]
    saida = []
    for vol in range(1, 9):
        por_linha = defaultdict(list)
        for (n, d), m in mapas[vol].items():
            por_linha[n].append((d, m, supl.get((n, d), 0)))
        for n, toks in por_linha.items():
            r = separar(todas[n - 1], toks)
            if r:
                d, k, m1, s1, metodo, conf = r
                l = todas[n - 1]
                saida.append(dict(volume=vol, linha=n, desloc=d, verbete=re.split(r"[.,(:;]", l, maxsplit=1)[0][:40],
                                  palavras=k, no_volume=m1, no_suplemento=s1, metodo=metodo, confianca=conf,
                                  inicio_do_acrescimo=l[d:d + 60]))
    with open(SAIDA, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(saida[0]))
        w.writeheader()
        w.writerows(saida)
    for vol in range(1, 9):
        r = [x for x in saida if x["volume"] == vol]
        print(f"vol. {vol}: {len(r)} acréscimos, {sum(x['palavras'] for x in r)} palavras, "
              f"{sum(x['confianca'] == 'baixa' for x in r)} de confiança baixa, "
              f"{sum(x['desloc'] == 0 for x in r)} linhas inteiras")


if __name__ == "__main__":
    main()
