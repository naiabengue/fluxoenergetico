# Fluxo Energético

Publicação digital sobre energia em Portugal e na União Europeia. Este repositório contém tudo o que é preciso: o código, as 41 fontes, os dados recolhidos, os artigos e o site. A operação é automática e custa **0 €** (só o domínio, já existente, tem custo próprio).

Endereço: https://naiabengue.com/fluxoenergetico/news/ · Instagram: @fluxoenergetico.pt · Edição e responsabilidade: Naiabengue.

## Como funciona

```
Fontes oficiais ─► Recolha (GitHub Actions, lançada pelo relógio no Apps Script) ─► data/items/*.jsonl
     │
     ├─► Peças de dados (EIA, BCE, GIE) ─► sem IA ─► site ─► Instagram (recuperação das 9h40)
     │
     └─► 08:30 email com até 6 manchetes, só de Portugal e da UE ─► «Escolher»
                                                                     │
                                                 Redação com IA, só o texto (Gemini/Mistral)
                                                                     │
                                          Validação bloqueante (números, cópia, evidência, repetição);
                                          recusa corrigível → a IA reescreve só isso, até 2 vezes
                                                                     │
                                 ┌───────────────────────────────────┴──────────────────────┐
              até 27/12/2026: pull request + email de validação                depois de 27/12: publica
                                 └──────────── «Aprovar» ────────────┬──────────────────────┘
                                                                     │
                            imagem do tema ─► site (GitHub Pages) ─► carrossel dessa notícia ─► Instagram
```

Pormenores no [manual](docs/MANUAL.md) (1.5.1 a 1.5.4) e na [arquitetura](docs/ARQUITETURA.md).

## Comandos

```bash
pip install -r requirements.txt
python -m pytest -q                  # testes
python -m fluxo daily                # recolha + peças de dados (desde 03/12/2026 não redige notícias)
python -m fluxo notify-suggestions   # email das 8h30 com as manchetes do dia
python -m fluxo choose --day AAAA-MM-DD --n K   # redige a manchete escolhida (código em CHOICE_TOKEN)
python -m fluxo article-image --slug <slug>     # imagem do tema, depois de aprovar
python -m fluxo instagram --slug <slug>         # carrossel dessa notícia (sem --slug: recuperação)
python -m fluxo instagram-skip --slug <slug> --reason "…"   # nunca levar o artigo ao Instagram
python -m fluxo build --out _site --subdir news   # gera o site em _site/news (raiz redireciona)
python -m fluxo audit                # testa as fontes e escreve docs/ESTADO-FONTES.md
python -m fluxo status               # resumo das últimas execuções (docs/ESTADO.md)
```

## Documentação

- [Manual de manutenção e primeira configuração](docs/MANUAL.md)
- [Arquitetura](docs/ARQUITETURA.md)
- [Estado das fontes](docs/ESTADO-FONTES.md) e [estado das execuções](docs/ESTADO.md) (gerados automaticamente)
- Configuração editorial: [`config/editorial.yaml`](config/editorial.yaml); fontes: [`config/sources.yaml`](config/sources.yaml); site: [`config/site.yaml`](config/site.yaml)
