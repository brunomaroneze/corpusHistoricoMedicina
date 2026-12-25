"""
Etapa 2 da conversão do Bluteau (Vocabulario Portuguez e Latino) para TEI: TXT -> TEI.

Entrada: obras/bluteauintegral.txt (um verbete por linha) e o mapa de páginas
gerado por scripts/bluteau_mapa_paginas.py. Saída: um XML por volume.

Marcação (só estrutura; a transcrição não é alterada):
  - cada linha do TXT -> <entry>; a cabeça (até o primeiro ".", "(", "," ou ":", aceitando
    variantes ligadas por "ou") -> <form>;
  - o resto do verbete é dividido nos "§" (quebras de parágrafo do TXT) -> um <sense> por trecho,
    como no Vandelli ("mesmo que não seja de fato uma segunda acepção");
  - "{ ... }" (abonações de autores portugueses) -> <cit type="abonacao"><quote>...</quote></cit>;
    um "§" dentro da abonação (versos) -> <lb/>;
  - <pb n facs/> no ponto indicado pelo mapa; páginas sem âncora ou de baixa confiança recebem
    <!-- REVISAR --> (as sem âncora ficam numa posição estimada).
  - As linhas iniciadas por "* " (verbetes do Supplemento, vols. 9-10) são excluídas dos vols. 1-8.
  - Com --separacao (vols. 3-10), os acréscimos do Supplemento que o TXT fundiu nos verbetes dos
    vols. 1-8 passam para os vols. 9-10 (ver bluteau_separar_suplemento.py), com a cabeça repetida
    em <form type="suprida">.
  - Nas abonações dos vols. 9-10, "{( citação.* referência )}" -> <quote> e <bibl>.
Não atribui xml:id (isso é feito depois da conferência).

Uso:
  python scripts/bluteau_txt2tei.py --volume 1 --linhas 1-4349 \
      --mapa obras/bluteau01_paginas.csv \
      --saida obras/bluteau01.xml

O TXT foi retirado do repositório em 24/12/2026, depois de conferido que todo o seu texto está em
obras/bluteau01.xml a bluteau10.xml. Para rodar este script, recupere-o do histórico do Git:
  git show 65152a2:obras/bluteauintegral.txt > obras/bluteauintegral.txt

NÃO regenerar os XML: eles já foram editados depois. No vol. 4, o trecho "interlocutoria" a
"intervallar-se" (n683-n688) foi transcrito das imagens; no vol. 10, os vocabulários e a "Apologia
do Autor" (n332-n931) entraram pelo OCR; nos vols. 1 e 2, saíram os acréscimos do Supplemento.
"""
import argparse
import csv
import re
import unicodedata
from html import escape
from pathlib import Path

from bluteau_separar_suplemento import ler_separacao, linhas_do_volume

RAIZ = Path(__file__).resolve().parent.parent
OBRAS = RAIZ / "obras"
CACHE = OBRAS / "bluteau_ia"
PB = ""  # marcador provisório da posição de um <pb/>

# volume: (letras, ano). As folhas de rosto dos dez volumes foram conferidas nas imagens.
VOLUMES = {
    1: ("A", "1712"),
    2: ("B-C", "1712"),
    3: ("D-E", "1712"),
    4: ("F-J", "1713"),
    5: ("K-N", "1716"),
    6: ("O-P", "1720"),
    7: ("Q-S", "1720"),
    8: ("T-Z", "1721"),
    9: ("Supplemento, parte I, A-L", "1727"),
    10: ("Supplemento, parte II, M-Z", "1728"),
}
SUPLEMENTO = {9, 10}
TITULO_SUPLEMENTO = "Supplemento ao Vocabulario Portuguez e Latino"

COIMBRA = ("Coimbra", "No\n          Collegio das Artes da Companhia de Jesu")
SYLVA = "Na\n          Officina de Pascoal da Sylva"
IMPRENTA = {
    1: COIMBRA, 2: COIMBRA, 3: COIMBRA,
    4: ("Coimbra", "No\n          Real Collegio das Artes da Companhia de Jesu"),
    5: ("Lisboa", SYLVA), 6: ("Lisboa", SYLVA), 7: ("Lisboa", SYLVA),
    8: ("Lisboa Occidental", SYLVA),
    9: ("Lisboa Occidental", "Na\n          Officina de Joseph Antonio da Sylva"),
    10: ("Lisboa Occidental", "Na\n          Patriarcal Officina da Musica"),
}

# Letras de cada volume: (letra, 1.ª linha do TXT). Cada letra vira um <div type="letra">.
LETRAS = {
    1: [("A", 1)],
    2: [("B", 4350), ("C", 5972)],
    3: [("D", 10151), ("E", 12500)],
    4: [("F", 15503), ("G", 16807), ("H", 17893), ("I", 18455)],
    5: [("L", 20085), ("M", 21245), ("N", 23408)],
    6: [("O", 23981), ("P", 24693)],
    7: [("Q", 27798), ("R", 28064), ("S", 29912)],
    8: [("T", 32347), ("V", 34307), ("X", 35499), ("Y", 35576), ("Z", 35591)],
    9: [("A", 1), ("B", 4350), ("C", 5972), ("D", 10151), ("E", 12500), ("F", 15503), ("G", 16807),
        ("H", 17893), ("I", 18455), ("L", 20085)],
    10: [("M", 21245), ("N", 23408), ("O", 23981), ("P", 24693), ("Q", 27798), ("R", 28064),
         ("S", 29912), ("T", 32347), ("V", 34307), ("X", 35499), ("Y", 35576), ("Z", 35591)],
}

# A letra K não está no TXT: entra pelo OCR, sem revisão, antes da letra L.
# volume: (letra, primeira folha, última folha, número da primeira página)
LETRA_OCR = {5: ("K", 32, 33, 1), 9: ("K", 671, 675, 538)}

# Folhas cujo texto falta no TXT: o <pb/> vai para o início da linha indicada, com comentário.
SEM_TEXTO = {4: {f: 19668 for f in range(684, 689)}}

# Volumes cuja folha de rosto (conferida na imagem) é igual à do vol. 1.
ROSTO_COIMBRA = {1, 2, 3}

# Parágrafos do teiHeader que mudam de volume para volume.
NOTA_LIXO = {
    1: """
          Alguns trechos de navegação do site que ficaram no meio do texto copiado foram
          excluídos; num desses pontos, o fim do verbete "arma" foi perdido na cópia.""",
}
NOTA_PAGINACAO = {
    1: """A paginação impressa
          deste volume é irregular (por exemplo, a imagem n430 traz o número 323 e a n621, o 547),
          e os números ainda devem ser conferidos nas imagens.""",
    2: """Neste volume, a
          paginação recomeça em 1 na letra C (imagem n224). Nas imagens n736 a n743, o impresso
          numera as duas colunas de cada página, e não a página (513 e 514, 515 e 516 ... 527 e
          528); nesses casos, o atributo <att>n</att> traz os dois números ("513-514"). Os números
          coincidem com os do Internet Archive, mas ainda devem ser conferidos nas imagens.""",
    3: """Neste volume, a
          paginação recomeça em 1 na letra E (imagem n326).""",
    4: """Neste volume, a
          paginação recomeça em 1 em cada letra: G (imagem n260), H (n424) e I (n516). O texto das
          páginas 169 a 173 da letra I (imagens n684 a n688) falta quase todo no TXT; essas quebras de página
          estão em posição estimada, e o texto deve ser completado a partir das imagens.""",
    5: """A letra K (páginas 1 e
          2, imagens n32 e n33) não consta do TXT e foi incluída a partir do OCR, sem revisão.""",
    8: """O volume traz
          ainda, depois da letra Z, um "Diccionario Castellano, y Portuguez" (imagens n666 a n858), que
          não consta do TXT e não foi incluído.""",
    9: """A letra K (páginas
          538 a 542, imagens n671 a n675) não consta do TXT e foi incluída a partir do OCR, sem
          revisão.""",
    10: """Depois da
          letra Z, o volume traz ainda licenças, outros dez vocabulários e uma "Apologia do Autor"
          (imagens n332 a n931), que não constam do TXT e não foram incluídos.""",
}
NOTA_SUPLEMENTO_ANTIGA = """
        <p>Os verbetes do Supplemento (volumes 9 e 10), que no TXT aparecem intercalados na ordem
          alfabética e marcados com asterisco, não fazem parte deste arquivo.</p>"""
NOTA_SUPLEMENTO_VOCABULARIO = """
        <p>Os verbetes do Supplemento (volumes 9 e 10), que no TXT aparecem intercalados na ordem
          alfabética e marcados com asterisco, não fazem parte deste arquivo. O TXT também junta, sem
          marca, no fim de verbetes deste volume, os acréscimos que o Supplemento traz para eles
          (muitas vezes iniciados por "Vid. tom. 2. do Vocabulario"). Esses acréscimos foram
          identificados automaticamente, comparando o TXT com o OCR deste volume e com o do
          Supplemento (script scripts/bluteau_separar_suplemento.py; lista em
          bluteau_suplemento_fundido.csv), e transferidos para os volumes 9 e 10. Os verbetes em que
          o ponto de separação é incerto estão precedidos do comentário "REVISAR"; acréscimos muito
          curtos podem não ter sido identificados.</p>"""
NOTA_SUPLEMENTO_PROPRIA = """
        <p>No TXT, os verbetes do Supplemento aparecem intercalados com os dos volumes 1 a 8, na ordem
          alfabética: os verbetes novos estão marcados com asterisco no início (aqui suprimido), mas
          os acréscimos a verbetes já existentes foram juntados, sem marca, ao fim do verbete
          original. Esses acréscimos foram identificados automaticamente, comparando o TXT com o OCR
          (script scripts/bluteau_separar_suplemento.py; lista em bluteau_suplemento_fundido.csv).
          Como o TXT não repete a cabeça desses verbetes, ela foi suprida a partir do verbete
          original, no elemento <gi>form</gi> com <att>type</att> "suprida", e pode diferir da que
          está no impresso. Os verbetes em que o ponto de separação é incerto estão precedidos do
          comentário "REVISAR"; acréscimos muito curtos podem não ter sido identificados.</p>
        <p>Nas abonações em que o TXT separa a citação da referência com um asterisco, a citação foi
          marcada com <gi>quote</gi> e a referência com <gi>bibl</gi>, e o asterisco foi suprimido.</p>"""

PALAVRA = r"[^\s.,(:;{§*]+(?: [^\s.,(:;{§*]+){0,7}"
# palavras que abrem a definição quando a cabeça não termina em ponto no TXT
INICIO_DEFINICAO = {"He", "Derivase", "Deriva-se", "Cousa", "Val", "Termo", "Tomase", "Toma-se",
                    "Diz-se", "Dizse", "Chamaõ", "Chamão", "Assim", "Nome", "Lugar", "Especie"}
FORMA = re.compile(rf"^({PALAVRA}(?:,? ou {PALAVRA})*)(?=[.,(:;]|$)")


def esc(s):
    return escape(s, quote=False)


def facs(vol, folha):
    return f"https://archive.org/download/002994-{vol:02d}-completo/page/n{folha}.jpg"


def ler_mapa(caminho):
    with open(caminho, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def posicoes_pb(mapa, linhas_txt, sem_ancora=()):
    """Lista de (linha, deslocamento, folha, revisar) em ordem; estima as folhas sem âncora
    no meio do texto entre as âncoras vizinhas."""
    ancoradas = [r for r in mapa if r["linha_txt"]]
    ultima = int(ancoradas[-1]["folha"])
    linhas_ord = sorted(linhas_txt)
    res = []
    for idx, r in enumerate(mapa):
        folha = int(r["folha"])
        if folha > ultima:
            break
        if r["linha_txt"]:
            conf = float(r["confianca"] or 0)
            rev = "posição do pb incerta (confiança %.2f)" % conf if conf < 0.5 else ""
            res.append([int(r["linha_txt"]), int(r["desloc"]), folha, rev])
            continue
        if folha in sem_ancora:  # texto da letra vindo do OCR: o <pb/> sai com ele
            continue
        # sem âncora: ponto médio entre a âncora anterior e a seguinte
        a = res[-1] if res else [linhas_ord[0], 0]
        b = next(x for x in mapa[idx + 1:] if x["linha_txt"])
        la, lb = a[0], int(b["linha_txt"])
        entre = [n for n in linhas_ord if la <= n <= lb]
        n = entre[len(entre) // 2]
        desl = 0 if n != la else a[1] + 1
        res.append([n, desl, folha, "pb sem âncora no OCR; posição estimada"])
    return res


def inserir_marcadores(linha, desls):
    """Insere PB nos deslocamentos (em ordem decrescente para não alterar os anteriores).
    Ajusta para o início da palavra, se cair no meio de uma."""
    for d in sorted(desls, reverse=True):
        while 0 < d < len(linha) and not linha[d - 1].isspace() and linha[d - 1] not in "§{}":
            d -= 1
        linha = linha[:d] + PB + linha[d:]
    return linha


class Saida:
    def __init__(self, pbs):
        self.pbs = iter(pbs)

    def texto(self, s):
        out = []
        for i, parte in enumerate(s.split(PB)):
            if i:
                out.append(self.pb_xml(next(self.pbs)))
            out.append(esc(parte))
        return "".join(out)

    @staticmethod
    def pb_xml(pb):
        folha, n, vol, rev = pb
        r = f'<!-- REVISAR: {rev} -->' if rev else ""
        return f'{r}<pb n="{n}" facs="{facs(vol, folha)}"/>'


# Rótulos de uso: "(Termo de Medico.)", "(Termos de Medicos, Cirurgioens, & c.)" e, sem
# parênteses, "Termo de navio." (só com maiúscula e preposição, para não pegar "termo" comum).
USG_PAR = r"(?<=\()(?:Termos?|termos?) [^()§{}]{2,60}?(?=\))"
USG_SEM = r"(?<![(\w])Termos? (?:de|da|do|dos|das) [^.()§{}]{2,40}?\."
# Remissões: "Vid." + alvo até o ponto (o ponto final fica fora do <xr>).
XR = r"Vid\.\s*[^.§{}]{1,70}?(?=\.|§|\{|$)"
MARCAS = re.compile(rf"(?P<usg>{USG_PAR}|{USG_SEM})|(?P<xr>{XR})")
# Nos vols. 9-10, "Vid. tom. 2. do Vocabulario", "Vid. Medrar, tom. 5. do Vocabulario" inteiros.
XR_VOCAB = (r"Vide?\.?\s*[^.§{}]{0,40}?(?:\btom[.o]*\s?(?:\d|[IVX]+)[.º]*|\b(?:\d|[IVX]+)[.º]* tom[.o]*)"
            r" d[oe] Vocab\w*")
MARCAS_SUPLEMENTO = re.compile(rf"(?P<usg>{USG_PAR}|{USG_SEM})|(?P<xr>(?i:{XR_VOCAB})|{XR})")
XR_FIXAS = ("no seu lugar", "nos seus lugares", "no seo lugar", "nos seos lugares", "na palavra ",
            "no seu proprio lugar", "em seu lugar")
ENTRADAS = set()  # cabeças de todo o TXT, normalizadas (preenchido em main)


def sem_acento(s):
    s = unicodedata.normalize("NFD", s)
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def remissao_valida(texto):
    """"Vid. Abrigo" é remissão a outro verbete; "Vid. Mon. Lusit." é referência bibliográfica.
    Aceita alvo que começa com maiúscula e é cabeça de algum verbete, ou fórmula fixa."""
    alvo = texto[4:].strip().replace(PB, "")
    if alvo.startswith(XR_FIXAS):
        return True
    m = re.match(r"[^\s,;:&]+", alvo)
    return bool(m) and m.group()[:1].isupper() and sem_acento(m.group()) in ENTRADAS


def marcar(t, out, suplemento=False):
    """Texto de um trecho com <usg type="dom"> e <xr type="see"> marcados."""
    partes, cursor = [], 0
    for m in (MARCAS_SUPLEMENTO if suplemento else MARCAS).finditer(t):
        if m.group("xr") and not (suplemento and re.fullmatch(XR_VOCAB, m.group(), re.I)) and not remissao_valida(m.group()):
            continue
        fim = m.end()
        while fim > m.start() and t[fim - 1] in " ,;:":  # "Vid. Destra, ..." -> sem a vírgula
            fim -= 1
        partes.append(out.texto(t[cursor:m.start()]))
        if m.group("usg"):
            partes.append(f'<usg type="dom">{out.texto(t[m.start():fim])}</usg>')
        else:
            partes.append(f'<xr type="see">{out.texto(t[m.start():fim])}</xr>')
        cursor = fim
    partes.append(out.texto(t[cursor:]))
    return "".join(partes)


def segmentos(corpo, log, nlinha):
    """Divide o corpo do verbete em trechos de <sense>; cada trecho é uma lista de
    ("txt", s) e ("cit", s). Os "§" dentro de { } não dividem."""
    # pares de chaves equilibrados
    pares, pilha = {}, []
    for i, c in enumerate(corpo):
        if c == "{":
            pilha.append(i)
        elif c == "}" and pilha:
            pares[pilha.pop()] = i
    if pilha or corpo.count("}") != len(pares):
        log.append(f"linha {nlinha}: chaves desequilibradas (mantidas como texto)")
    sens, atual, buf, i = [], [], [], 0
    while i < len(corpo):
        c = corpo[i]
        if c == "{" and i in pares:
            if buf:
                atual.append(("txt", "".join(buf))); buf = []
            atual.append(("cit", corpo[i + 1:pares[i]]))
            i = pares[i] + 1
            continue
        if c == "§":
            if buf:
                atual.append(("txt", "".join(buf))); buf = []
            sens.append(atual); atual = []
        else:
            buf.append(c)
        i += 1
    if buf:
        atual.append(("txt", "".join(buf)))
    sens.append(atual)
    # trechos vazios (p. ex. "§§") somem; o marcador de página não pode sumir
    return [s for s in sens if any(t.strip() or PB in t for _, t in s)]


def cabeca_suprida(linha):
    """Cabeça do verbete original, para o acréscimo do Supplemento fundido nele."""
    m = re.search(r"<form>(.*?)</form>", verbete_xml(linha, 0, Saida([]), []))
    return m.group(1)


REFERENCIA = re.compile(r"^([^*]*[^*\s])\*\s+([^*]+)$", re.S)


def abonacao_xml(t, out, suplemento):
    def versos(s):
        return "<lb/>".join(out.texto(v) for v in s.strip().split("§"))
    m = REFERENCIA.match(t) if suplemento else None
    if m:
        return (f'<cit type="abonacao"><quote>{versos(m.group(1))}</quote> '
                f'<bibl>{versos(m.group(2))}</bibl></cit>')
    return f'<cit type="abonacao"><quote>{versos(t)}</quote></cit>'


def verbete_xml(linha, nlinha, out, log, suplemento=False, suprida=None):
    pb_antes = ""
    while linha.startswith(PB):
        pb_antes += out.texto(PB)
        linha = linha[1:]
    m = FORMA.match(linha)
    if suprida is not None:
        forma, corpo = "", linha
    elif m:
        fim = m.end()
        palavras = m.group(1).split()
        corte = next((i for i, w in enumerate(palavras) if i and w in INICIO_DEFINICAO), None)
        if corte is None and len(palavras) > 1 and palavras[0][:1].islower() and palavras[1][:1].isupper():
            corte = 1  # "abanîco Leque." -> cabeça "abanîco" (falta o ponto no TXT)
        if corte is not None:  # "aragonès Cousa de Aragaõ" -> cabeça "aragonès"
            fim = len(" ".join(palavras[:corte]))
        elif len(palavras) > 3 and not linha[fim:fim + 1] == ".":
            fim = len(palavras[0])  # frase longa sem ponto: provavelmente já é a definição
        if fim < len(linha) and linha[fim] == ".":
            fim += 1
        forma, corpo = linha[:fim], linha[fim:]
    else:
        log.append(f"linha {nlinha}: cabeça não reconhecida: {linha[:40]!r}")
        forma, corpo = linha.split(" ", 1)[0], " " + linha.split(" ", 1)[1] if " " in linha else ""
    partes = [f"{pb_antes}<entry>", f"<form>{out.texto(forma.strip())}</form>" if suprida is None
              else f'<form type="suprida">{suprida}</form>']
    for sen in segmentos(corpo, log, nlinha):
        xml = []
        for tipo, t in sen:
            if tipo == "txt":
                xml.append(marcar(t, out, suplemento))
            else:
                xml.append(abonacao_xml(t, out, suplemento))
        partes.append("<sense>" + "".join(xml).strip() + "</sense>")
    partes.append("</entry>")
    return "\n            ".join(partes)


NOTA_PRELIMINARES = """
        <p>Os textos preliminares do volume (dedicatória, poemas, licenças, prólogo, catálogos de
          autores e abreviaturas) foram incluídos a partir do OCR do Internet Archive, sem revisão:
          o s longo aparece quase sempre como f, há muitas palavras estropiadas, as vinhetas e
          capitulares viraram sequências de letras sem sentido, e as páginas em que o OCR é quase
          todo ilegível estão precedidas do comentário "REVISAR". Cada linha do OCR foi
          marcada como <gi>p</gi>, e as palavras partidas no fim da linha foram juntadas. As
          páginas sem numeração impressa têm, no atributo <att>n</att>, a indicação "não numerada"
          seguida de um número sequencial. Esses textos devem ser revistos na conferência.</p>"""

CABECALHO = """<?xml version='1.0' encoding='UTF-8'?>
<?xml-model href="tei_dhtb.rng" schematypens="http://relaxng.org/ns/structure/1.0" type="application/xml"?>
<TEI xmlns="http://www.tei-c.org/ns/1.0">
  <teiHeader>
    <fileDesc>
      <titleStmt>
        <title>"{titulo}" de Bluteau, volume {vol} ({letras}): Transcrição
          digital</title>
      </titleStmt>
      <publicationStmt>
        <p>Transcrito para uso do projeto Dicionário Histórico de Termos da Biologia
          (https://dicbio.org/), coordenado pelo Prof. Dr. Bruno Oliveira Maroneze.</p>
      </publicationStmt>
      <sourceDesc>
        <bibl><author>BLUTEAU, Raphael</author>. <title>{titulo}</title>.
          <biblScope unit="volume">{vol}</biblScope> ({letras}). <pubPlace>{local}</pubPlace>: {oficina}, <date when="{ano}">{ano}</date>. Disponível em:
          https://archive.org/details/002994-{vol:02d}-completo.</bibl>
      </sourceDesc>
    </fileDesc>
    <encodingDesc>
      <editorialDecl>
        <p>O texto dos verbetes provém da transcrição integral da obra publicada no Corpus
          Lexicográfico do Português (DICIweb), copiada do site em formato TXT (arquivo
          bluteauintegral.txt) e cedida ao projeto. O site não é atualizado desde 2011 e não traz
          informação sobre licença de uso. A transcrição já substituía o s longo (ſ) por s e não
          registra itálicos, versaletes nem a paginação. A ortografia foi mantida como está no TXT.{nota_lixo}</p>
        <p>No TXT, cada verbete ocupa uma linha. Cada um foi marcado com o elemento
            <gi>entry</gi>, com a cabeça no elemento <gi>form</gi> (incluídas as variantes ligadas
          por "ou"). O texto do verbete foi dividido nas quebras de parágrafo do TXT (sinal §); cada
          trecho foi marcado com o elemento <gi>sense</gi>, mesmo quando não se trata de uma nova
          acepção (frases, exemplos e subentradas também começam novo parágrafo). As abonações de
          autores portugueses, que no TXT vêm entre chaves, foram marcadas com os elementos
            <gi>cit</gi> (com <att>type</att> "abonacao") e <gi>quote</gi>; a referência
          bibliográfica ainda está dentro de <gi>quote</gi>. Dentro das abonações, o sinal § (quebra
          de verso) foi marcado com <gi>lb</gi>. Essa marcação foi feita automaticamente (script
          scripts/bluteau_txt2tei.py) e ainda não foi conferida.</p>
        <p>Também foram marcados automaticamente: os rótulos de domínio ("Termo de Medico", "Termo
          Forense" etc.), com o elemento <gi>usg</gi> e o atributo <att>type</att> "dom"; e as
          remissões a outros verbetes ("Vid. Abrigo", "Vid. no seu lugar"), com o elemento
            <gi>xr</gi> e o atributo <att>type</att> "see". Só se marcou como remissão o "Vid." seguido
          de uma palavra com maiúscula que é cabeça de algum verbete, ou de uma fórmula como "no seu
          lugar"; as remissões a obras ("Vid. Mon. Lusit.") ficaram sem marcação.</p>
        <p>Em alguns verbetes, o TXT traz duas formas da cabeça separadas por ".*" (por exemplo,
          "abbâde.* abbade"), correspondentes à cabeça em versal e à sua repetição com acento no
          impresso ("ABBADE, Abbâde."). O asterisco foi mantido como está no TXT.</p>{nota_suplemento}
        <p>As quebras de página (<gi>pb</gi>) foram localizadas automaticamente, alinhando o TXT
          com o OCR das imagens do Internet Archive (script scripts/bluteau_mapa_paginas.py); a
          posição pode variar em uma ou duas palavras. As quebras de posição incerta estão
          precedidas do comentário "REVISAR". Quando uma palavra se divide entre duas páginas, o
          elemento <gi>pb</gi> foi incluído antes da palavra, de modo a não quebrá-la.</p>
        <p>O atributo <att>n</att> de <gi>pb</gi> traz o número impresso da página, mas por ora
          esse número é provisório: foi lido automaticamente no OCR e completado pela sequência
          (arquivo bluteau{vol:02d}_paginas.csv, coluna "origem_pagina"). {nota_paginacao}</p>
        <p>As imagens (fac-símiles) das páginas são as da Biblioteca Brasiliana Guita e José
          Mindlin (USP), reproduzidas no repositório digital Internet Archive (item
          002994-{vol:02d}-completo), com a marca de domínio público. O URL de cada imagem segue o padrão
            <code>https://archive.org/download/002994-{vol:02d}-completo/page/nXXX.jpg</code>, onde
            <code>XXX</code> é o número sequencial da imagem no item, a partir de 0. Cada elemento
            <gi>pb</gi>, bem como o elemento <gi>titlePage</gi>, contém o atributo <att>facs</att>
          com o URL da imagem correspondente.</p>
{nota_preliminares}
      </editorialDecl>
      <projectDesc>
        <p>Este arquivo foi produzido para uso no projeto "Dicionário Histórico de Termos da
          Biologia", acessível pelo site https://dicbio.org/.</p>
      </projectDesc>
    </encodingDesc>
  </teiHeader>
  <text>
"""

ROSTO = """    <front>
      <titlePage facs="{facs}">
        <docTitle>
          <titlePart type="main">VOCABULARIO PORTUGUEZ, E LATINO,</titlePart>
          <titlePart type="desc">AULICO, ANATOMICO, ARCHITECTONICO, BELLICO, BOTANICO, Brasilico,
            Comico, Critico, Chimico, Dogmatico, Dialectico, Dendrologico, Ecclesiastico,
            Etymologico, Economico, Florifero, Forense, Fructifero, Geographico, Geometrico,
            Gnomonico, Hydrographico, Homonymico, Hierologico, Ichtyologico, Indico, Isagogico,
            Laconico, Liturgico, Lithologico, Medico, Musico, Meteorologico, Nautico, Numerico,
            Neoterico, Ortographico, Optico, Ornithologico, Poetico, Philologico, Pharmaceutico,
            Quidditativo, Qualitativo, Quantitativo, Rethorico, Rustico, Romano; Symbolico,
            Synonimico, Syllabico, Theologico, Terapteutico, Technologico, Uranologico,
            Xenophonico, Zoologico, AUTORIZADO COM EXEMPLOS DOS MELHORES ESCRITORES PORTUGUEZES, E
            LATINOS; E OFFERECIDO A ELREY DE PORTUGUAL, D. JOAÕ V.</titlePart>
        </docTitle>
        <byline>PELO PADRE <docAuthor>D. RAPHAEL BLUTEAU</docAuthor> CLERIGO REGULAR, DOUTOR NA
          SAGRADA Theologia, Prêgador da Raynha de Inglaterra, Henriqueta Maria de França, &amp;
          Calificador no sagrado Tribunal da Inquisiçaõ de Lisboa.</byline>
        <docImprint><pubPlace>COIMBRA</pubPlace> No Collegio das Artes da Companhia de JESU Anno de
            <docDate when="1712">1712</docDate>. Com todas as licenças necessarias.</docImprint>
      </titlePage>
{preliminares}
    </front>
"""


ASSUNTOS = """AULICO, ANATOMICO, ARCHITECTONICO, {bellico}, {botanico}, Brasilico,
            Comico, Critico, Chimico, Dogmatico, Dialectico, Dendrologico, Ecclesiastico,
            Etymologico, Economico, Florifero, Forense, Fructifero, Geographico, Geometrico,
            Gnomonico, Hydrographico, Homonymico, Hierologico, Ichtyologico, Indico, Isagogico,
            Laconico, Liturgico, Lithologico, Medico, Musico, Meteorologico, Nautico, Numerico,
            Neoterico, Ortographico, Optico, Ornithologico, Poetico, Philologico, Pharmaceutico,
            Quidditativo, Qualitativo, Quantitativo, Rhetorico, Rustico, Romano, Symbolico,
            {synonimico}, Syllabico, Theologico, {terapeutico}, Technologico, Uranologico,
            Xenophonico, Zoologico"""


def rosto(url, titulo, desc, autor, imprenta):
    return f"""    <front>
      <titlePage facs="{url}">
        <docTitle>
          <titlePart type="main">{titulo}</titlePart>
          <titlePart type="desc">{desc}</titlePart>
        </docTitle>
        <byline>{autor}</byline>
        <docImprint>{imprenta}</docImprint>
      </titlePage>
{{preliminares}}
    </front>
"""


def rosto_volume(vol, url):
    """Folha de rosto dos vols. 4-10, transcrita das imagens (s longo -> s)."""
    if vol == 4:
        return rosto(url, "VOCABULARIO PORTUGUEZ, E LATINO,",
                     ASSUNTOS.format(bellico="BELLICO", botanico="BOTANICO", synonimico="Synonimico",
                                     terapeutico="Terapteutico") + """.
            AUTORIZADO COM EXEMPLOS DOS MELHORES ESCRITORES PORTUGUEZES, E LATINOS, E OFFERECIDO A
            EL-REY DE PORTUGAL, D. JOAÕ V.""",
                     """PELO PADRE <docAuthor>D. RAPHAEL BLUTEAU</docAuthor> CLERIGO REGULAR, DOUTOR NA
          SAGRADA THEOLOGIA, Prêgador da Rainha de Inglaterra, Henriqueta Maria de França, &amp;
          Calificador no sagrado Tribunal da Inquisiçaõ de Lisboa.""",
                     """<pubPlace>COIMBRA</pubPlace>, NO REAL COLLEGIO DAS ARTES DA COMPANHIA de JESU Com
          todas as Licenças necessarias. ANNO DOMINI <docDate when="1713">M. DCC. XIII</docDate>.""")
    if vol <= 8:
        local = "LISBOA OCCIDENTAL" if vol == 8 else "LISBOA"
        romano = {5: "M. DCCXVI.", 6: "M. DCCXX.", 7: "M. DCCXX.", 8: "M. DCCXXI."}[vol]
        pregador = "Prègador" if vol == 5 else "Prégador"
        return rosto(url, "VOCABULARIO PORTUGUEZ, &amp; LATINO,",
                     ASSUNTOS.format(bellico="Bellico", botanico="Botanico", terapeutico="Terapeutico",
                                     synonimico="Synonymico" if vol == 8 else "Synonimico") + f""",
            AUTHORIZADO COM EXEMPLOS {"dos" if vol == 8 else "Dos"} melhores Escritores Portuguezes, &amp; Latinos, E
            OFFERECIDO A ELREY DE PORTUGAL DOM JOAM V.""",
                     f"""PELO PADRE <docAuthor>D. RAPHAEL BLUTEAU</docAuthor>{"," if vol == 8 else ""} CLERIGO REGULAR, DOUTOR NA
          SAGRADA THEOLOGIA, {pregador} da Rainha de Inglaterra, Henriqueta Maria de França, &amp;
          Qualificador no sagrado Tribunal da {"Inquisição" if vol == 8 else "Inquisiçaõ"} de Lisboa.""",
                     f"""<pubPlace>{local}</pubPlace>, NA OFFICINA DE <publisher>PASCOAL DA SYLVA</publisher>,
          Impressor de Sua Magestade. <docDate when="{VOLUMES[vol][1]}">{romano}</docDate> Com todas as
          licenças necessarias.""")
    if vol == 9:
        return rosto(url, "SUPPLEMENTO AO VOCABULARIO PORTUGUEZ, E LATINO,",
                     """QUE ACABOU DE SAHIR A' LUZ, Anno de 1721. Dividido em oito
            volumes, DEDICADOS AO MAGNIFICO REY DE PORTUGAL D. JOAÕ V. PARTE PRIMEIRA.""",
                     """PELO PADRE <docAuthor>D. RAFAEL BLUTEAU</docAuthor>, Clerigo Regular, DOUTOR NA
          SAGRADA THEOLOGIA, PRE'GADOR DA Rainha da Grãa Bretanha, Henriqueta Maria de França,
          Qualificador do Santo Officio no Sagrado Tribunal da Inquisiçaõ de Lisboa, e Academico da
          Academia Real.""",
                     """<pubPlace>LISBOA OCCIDENTAL</pubPlace>, Na Officina de <publisher>JOSEPH ANTONIO DA
            SYLVA</publisher>, Impressor da Academia Real. <docDate when="1727">M. DCC. XXVII.</docDate>
          Com todas as licenças necessarias.""")
    return rosto(url, "SUPPLEMENTO AO VOCABULARIO PORTUGUEZ, E LATINO,",
                 """QUE ACABOU DE SAHIR A LUZ, ANNO DE M.DCC.XXI. DIVIDIDO EM OUTO
            VOLUMES DEDICADOS AO MAGNIFICO REY DE PORTUGAL, D. JOAÕ V. PARTE II.""",
                 """PELO P. <docAuthor>D. RAFAEL BLUTEAU</docAuthor> CLERIGO REGULAR, DOUTOR NA SAGRADA
          Theologia, Prègador da Rainha de Gram Bertanha, Henriqueta Maria de França, Qualificador do
          Santo Officio no sagrado Tribunal da Inquisiçaõ de Lisboa, e Academico da Academia Real.""",
                 """<pubPlace>LISBOA OCCIDENTAL</pubPlace>, NA <publisher>PATRIARCAL OFFICINA DA
            MUSICA</publisher> Anno de <docDate when="1728">M. DCC. XXVIII.</docDate> Com todas as
          licenças necessarias.""")


# Textos preliminares: (primeira folha, última folha, div/@type), conferidos nas imagens.
PRELIMINARES = {
    # o "_" vira espaço no sumário do site
    1: [(5, 11, "dedicatória"), (12, 21, "elogios"), (22, 25, "licenças"), (26, 29, "outros_elogios"),
        (30, 73, "prólogo"), (74, 92, "catálogo_dos_autores_portugueses"),
        (93, 97, "catálogo_por_matérias"), (98, 105, "abreviaturas_dos_livros_portugueses"),
        (106, 116, "notícia_dos_autores_latinos"), (117, 117, "abreviaturas_dos_autores_latinos")],
    4: [(6, 8, "elogios"), (9, 14, "licenças")],
    5: [(8, 10, "elogios"), (11, 15, "licenças"), (16, 30, "erratas")],
    6: [(6, 11, "licenças")],
    7: [(6, 7, "licenças")],
    8: [(5, 6, "licenças"), (7, 13, "erratas")],
    9: [(5, 9, "dedicatória"), (10, 39, "prólogo"), (40, 43, "elogios"), (44, 49, "licenças"),
        (50, 72, "erratas"), (74, 133, "catálogo_de_vocábulos_acrescentados")],
}


def ocr_paginas(vol):
    import gzip
    texto = gzip.decompress((CACHE / f"v{vol:02d}_hocr_searchtext.txt.gz").read_bytes()).decode("utf-8")
    indice = __import__("json").loads(
        gzip.decompress((CACHE / f"v{vol:02d}_hocr_pageindex.json.gz").read_bytes()).decode("utf-8"))
    return texto, indice


VOCABULARIO = set()  # palavras do TXT, normalizadas (preenchido em main)


def norm_ocr(w):
    s = sem_acento(w)
    for x, y in (("ſ", "s"), ("f", "s"), ("v", "u"), ("j", "i"), ("y", "i")):
        s = s.replace(x, y)
    return re.sub(r"[^a-z]", "", s)


def ilegivel(linhas):
    """Página cujo OCR é quase todo lixo (vinhetas, capitulares, falhas): menos da metade das
    palavras existe no vocabulário do próprio TXT."""
    palavras = [n for n in (norm_ocr(w) for w in " ".join(linhas).split()) if len(n) >= 3]
    boas = sum(1 for w in palavras if w in VOCABULARIO)
    return not palavras or boas < 0.5 * len(palavras)


def preliminares(vol, log):
    """<div>s dos textos preliminares, com o OCR do Internet Archive (sem revisão)."""
    if vol not in PRELIMINARES:
        return ""
    texto, indice = ocr_paginas(vol)
    saida, k = [], 0
    for ini, fim, tipo in PRELIMINARES[vol]:
        saida.append(f'      <div type="{tipo}">')
        k = paginas_ocr(vol, texto, indice, ini, fim, k, saida, log)
        saida.append("      </div>")
    return "\n".join(saida)


def letra_ocr(vol, log):
    """<div type="letra"> da letra que falta no TXT, com o OCR sem revisão."""
    letra, ini, fim, pagina = LETRA_OCR[vol]
    saida = [f'      <div type="letra" n="{letra}">',
             "        <!-- REVISAR: letra ausente do TXT; texto do OCR do Internet Archive, sem revisão -->"]
    paginas_ocr(vol, *ocr_paginas(vol), ini, fim, pagina - 1, saida, log, "")
    return "\n".join(saida + ["      </div>"]) + "\n"


def paginas_ocr(vol, texto, indice, ini, fim, k, saida, log, prefixo="não numerada "):
    """Páginas em <p>, uma por linha do OCR; devolve o último número usado."""
    for folha in range(ini, fim + 1):
        k += 1
        a, b = indice[folha][0], indice[folha][1]
        linhas = []
        for l in texto[a:b].split("\n"):
            l = re.sub(r"(\w)[-¬]\s+(\w)", r"\1\2", l).strip()  # palavra partida na linha
            if l:
                linhas.append(l)
        saida.append(f'        <pb n="{prefixo}{k}" facs="{facs(vol, folha)}"/>')
        if linhas and ilegivel(linhas):
            saida.append("        <!-- REVISAR: OCR ilegível nesta página -->")
            log.append(f"folha {folha}: OCR ilegível")
        for l in linhas:
            saida.append(f"        <p>{esc(l)}</p>")
    return k


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--txt", default=str(OBRAS / "bluteauintegral.txt"))
    ap.add_argument("--volume", type=int, required=True)
    ap.add_argument("--linhas", required=True)
    ap.add_argument("--mapa", required=True)
    ap.add_argument("--folha-rosto", type=int, default=4)
    ap.add_argument("--excluir", nargs="*", default=[],
                    help="intervalos de linhas que não são texto da obra (ex.: 3201-3212)")
    ap.add_argument("--separacao", default=None,
                    help="CSV de bluteau_separar_suplemento.py (vols. 3-10); o mesmo usado no mapa")
    ap.add_argument("--saida", required=True)
    a = ap.parse_args()
    vol = a.volume
    letras, ano = VOLUMES[vol]

    ini, fim = (int(x) for x in a.linhas.split("-"))
    todas = Path(a.txt).read_text(encoding="utf-8").splitlines()
    excluir = set()
    for intervalo in a.excluir:
        i0, i1 = (int(x) for x in intervalo.split("-"))
        excluir.update(range(i0, i1 + 1))
    suplemento = vol in SUPLEMENTO
    separacao = ler_separacao(a.separacao)
    incertos = set()
    if a.separacao:
        with open(a.separacao, encoding="utf-8") as f:
            incertos = {int(r["linha"]) for r in csv.DictReader(f) if r["confianca"] == "baixa"}
    linhas = linhas_do_volume(todas, ini, fim, suplemento, separacao, excluir)

    mapa = ler_mapa(a.mapa)
    _, k0, k1, _ = LETRA_OCR.get(vol, ("", 0, -1, 0))
    pbs = posicoes_pb(mapa, linhas.keys(), range(k0, k1 + 1))
    for pb in pbs:
        if pb[2] in SEM_TEXTO.get(vol, ()):
            pb[0], pb[1] = SEM_TEXTO[vol][pb[2]], 0
            pb[3] = "texto desta página ausente no TXT; pb em posição estimada"
    nums = {int(r["folha"]): r["pagina"] for r in mapa}
    por_linha = {}
    for n, d, folha, rev in pbs:
        por_linha.setdefault(n, []).append(d)
    for n, ds in por_linha.items():
        linhas[n] = inserir_marcadores(linhas[n], ds)
    out = Saida([(folha, nums[folha], vol, rev) for _, _, folha, rev in pbs])

    for l in todas:
        VOCABULARIO.update(norm_ocr(w) for w in l.split())
    for l in todas:  # cabeças de todos os volumes, para validar as remissões "Vid."
        m = re.match(r"\*?\s*([^\s.,(:;{§*]+)", l)
        if m:
            ENTRADAS.add(sem_acento(m.group(1)))
    log = []
    corpo = []
    for n in sorted(linhas):
        if linhas[n].startswith("FINIS."):  # fecho do vol. 8
            corpo.append((n, "          <trailer>" + "<lb/>".join(
                out.texto(v) for v in linhas[n].split("§")) + "</trailer>"))
            continue
        fundido = suplemento and separacao.get(n, 0) > 0
        rev = ""
        if n in incertos:
            rev = "<!-- REVISAR: separação incerta entre o verbete original e o acréscimo do Supplemento -->"
        corpo.append((n, "          " + rev + verbete_xml(
            linhas[n], n, out, log, suplemento,
            cabeca_suprida(todas[n - 1]) if fundido else None)))

    xml = CABECALHO.format(
        vol=vol, letras=letras, ano=ano, local=IMPRENTA[vol][0], oficina=IMPRENTA[vol][1],
        titulo=TITULO_SUPLEMENTO if suplemento else "Vocabulario Portuguez e Latino",
        nota_suplemento=NOTA_SUPLEMENTO_PROPRIA if suplemento else
        NOTA_SUPLEMENTO_VOCABULARIO if separacao else NOTA_SUPLEMENTO_ANTIGA, nota_lixo=NOTA_LIXO.get(vol, ""),
        nota_paginacao=NOTA_PAGINACAO.get(vol, "Os números ainda devem ser conferidos nas imagens."),
        nota_preliminares=NOTA_PRELIMINARES.format(vol=vol).strip("\n") if vol in PRELIMINARES
        else "        <p>Este volume não tem textos preliminares.</p>")
    if vol in ROSTO_COIMBRA:
        xml += ROSTO.format(facs=facs(vol, a.folha_rosto), preliminares=preliminares(vol, log)).replace(
            "\n\n    </front>", "\n    </front>")
    else:
        xml += rosto_volume(vol, facs(vol, a.folha_rosto)).replace(
            "{preliminares}", preliminares(vol, log)).replace("\n\n    </front>", "\n    </front>")
    xml += "    <body>\n"
    inicios = LETRAS[vol]
    for j, (letra, linha0) in enumerate(inicios):
        linha1 = inicios[j + 1][1] if j + 1 < len(inicios) else float("inf")
        bloco = [x for n, x in corpo if linha0 <= n < linha1]
        if letra == "L" and vol in LETRA_OCR:
            xml += letra_ocr(vol, log)
        xml += f'      <div type="letra" n="{letra}">\n'
        xml += "\n".join(bloco) + "\n"
        xml += "      </div>\n"
    xml += "    </body>\n  </text>\n</TEI>\n"
    restantes = sum(1 for _ in out.pbs)
    if restantes:
        log.append(f"ATENÇÃO: {restantes} <pb> não inseridos")
    Path(a.saida).write_text(xml, encoding="utf-8")
    print(f"{len(linhas)} verbetes, {len(pbs)} <pb> -> {a.saida}")
    for l in log:
        print(" ", l)


if __name__ == "__main__":
    main()
