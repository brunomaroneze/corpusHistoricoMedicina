# Corpus Histórico da Linguagem da Medicina em Português

Córpus de obras históricas impressas em língua portuguesa (séculos XVIII e XIX), sobre Medicina, Anatomia, Botânica e História Natural, transcritas e anotadas em TEI-XML.

Organização: **Maria José Bocorny Finatto** (UFRGS) e **Bruno Oliveira Maroneze** (UFGD).

O córpus é fruto da parceria entre o [*Dicionário Histórico de Termos da Biologia*](https://dicbio.org) e o projeto [*Lexicometria para uma Epidemiologia Histórica luso-brasileira*](https://sites.google.com/view/projeto38597). Pode ser consultado em https://corpus.dicbio.org.

## Estrutura do repositório

- `obras`: arquivos TEI-XML das obras, esquema de codificação (`tei_dhtb.odd` e `tei_dhtb.rng`) e mapas de páginas;
- `obras_txt`: versões em texto simples de algumas obras;
- `revisao`: ferramenta de conferência das transcrições e registro das páginas conferidas (ver `revisao/README.md`);
- `grafia`: tabela de correspondência entre as grafias antigas e a atual, usada na busca;
- `scripts`: *scripts* de preparação do córpus (conversão para TEI, marcação de frases, numeração de páginas, validação);
- `documentacao`: textos da documentação do córpus, exibidos no site.

O site é gerado pelo código do *Dicionário Histórico de Termos da Biologia* (repositório [dicbio](https://github.com/brunomaroneze/dicbio)), que lê os arquivos deste repositório.

## Como citar

FINATTO, Maria José Bocorny; MARONEZE, Bruno Oliveira (org.). **Corpus Histórico da Linguagem da Medicina em Português**. 2026. Disponível em: https://corpus.dicbio.org.

Os dados para citação também estão no arquivo [CITATION.cff](CITATION.cff).

## Licença

- **Transcrições, marcação e documentação:** [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) (ver [LICENSE.md](LICENSE.md), que descreve também os materiais de terceiros).
- ***Scripts* e ferramenta de conferência:** licença MIT (ver [LICENSE-CODE.md](LICENSE-CODE.md)).
