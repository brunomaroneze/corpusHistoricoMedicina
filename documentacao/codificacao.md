---
titulo: Codificação
autores: Maria José Bocorny Finatto; Bruno Oliveira Maroneze
---

# Codificação dos textos

Os textos que compõem o córpus estão sendo etiquetados com o emprego de etiquetas XML (também chamados de "elementos XML") que seguem o padrão [Text Encoding Initiative](https://tei-c.org/)). Os arquivos com a extensão .xml, bem como o arquivo RELAX-NG (*tei_dhtb.rng*) que contém as instruções para o emprego das etiquetas, estão na pasta `obras` do repositório.

Dentro do elemento **TeiHeader** de cada arquivo estão descritos os critérios de transcrição e de uso dos elementos TEI-XML. Os principais elementos empregados são os seguintes:

- **text** - Contém toda a parte textual de cada obra transcrita; é dividido em **front** (que contém a página de rosto e outros elementos pré-textuais), **body** (que contém o texto propriamente dito) e **back** (que contém índices e outros elementos pós-textuais);

- **div** - Indica subdivisões no texto, como partes, capítulos e subcapítulos;

- **p** - Delimita parágrafos;

- **s** - Delimita sentenças;

- **entry** - Delimita verbetes de dicionários (no caso das obras que são ou contêm dicionários, como a obra de Vandelli ou o segundo volume do *Compendio de Botanica* de Brotero). Dentro de cada verbete, o elemento **form** marca a palavra-entrada e o elemento **sense** indica o equivalente ou a explicação;

- **term** - Etiqueta que marca os termos que integram a nomenclatura do *Dicionário Histórico de Termos da Biologia*; pode vir acompanhada dos atributos *lemma* (lema), *norm* (forma ortográfica atualizada), *msd* (descrição morfossintática, como "plural" ou "feminino") e *senseNumber* (número da acepção);

- **w** - Etiqueta empregada para o registro de informações (inseridas como atributos) sobre palavras diversas do texto, mas que não são termos e não constam da nomenclatura do dicionário;

- **note** - Elemento que delimita notas de rodapé ou de margem de página;

- **foreign** - Indica que a palavra ou o trecho delimitado está numa língua diferente da portuguesa; o atributo *xml:lang* indica que língua é essa;

- **pb** - Elemento vazio que indica quebra de página da obra; o número da página que se inicia a partir desta marca é indicado no atributo *n*.

## Conferência das transcrições

As transcrições são conferidas página a página com as imagens das obras, numa ferramenta própria (pasta `revisao` do repositório). Cada correção enviada passa por revisão antes de ser incorporada, e as páginas já conferidas ficam registradas em `revisao/conferidas`, com o nome do revisor e a data.
