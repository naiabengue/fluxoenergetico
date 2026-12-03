# Arquitetura

Um só fornecedor (GitHub), um só idioma (Python), dados em ficheiros de texto versionados. Nada corre fora do GitHub e nada depende de um serviço pago.

## Componentes e onde vivem

| Etapa | Ferramenta | Onde ficam os dados |
| --- | --- | --- |
| Agendamento | Relógio externo no Google Apps Script (`apps-script/relogio.gs`, 7 acionadores, hora de Lisboa); no GitHub fica só o cron de reserva do diário (`.github/workflows/diario.yml`) | — |
| Recolha | `fluxo/collect` (RSS com feedparser — títulos com HTML e datas «mm/dd/aaaa - hh:mm», como os da ACER, são limpos; páginas HTML por padrão de URL; deteção de alteração de página) | `data/items/AAAA-MM.jsonl`, `data/state/seen.json` |
| Deduplicação | `fluxo/dedup.py` (URL canónico + semelhança de títulos) | `data/state/seen.json`, `data/state/processed.json` |
| Pontuação | `fluxo/scoring.py` (5 critérios, 100 pontos, bloqueios) | em memória; decisão registada em `processed.json` |
| Investigação | `fluxo/extract.py` (texto integral da página ou PDF da fonte) | em memória |
| Redação | Peças de dados: `fluxo/write/data_pieces.py` (regras). Notícias: `fluxo/write/news.py` + `fluxo/llm.py` (Gemini → compatível OpenAI → nenhum) | — |
| Validação | `fluxo/validate.py`; numa manchete escolhida, recusa corrigível → a IA reescreve só isso até 2 vezes (`fluxo/choose.py`, `news.revise_news`, `validation.max_revisions`) | rejeições em `data/rejected/AAAA-MM.jsonl` |
| Publicação | `fluxo/publish.py` | `content/articles/AAAA/MM/<slug>.md`, gráficos em `content/media/` |
| Revisão humana | um pull request por manchete escolhida, `revisao/escolha-AAAA-MM-DD-K` (até 27/12/2026) | ramo do pull request |
| Site | `fluxo/site/build.py` + Jinja2 → GitHub Pages (`publicar.yml`) | `_site/` (gerado, não versionado) |
| Instagram | `fluxo/instagram` (legenda, imagens IA por tema em `images.py`, carrossel JPEG, API); `instagram --slug` para a notícia aprovada, `select.recovery_picks` às 9h40, `instagram-skip` para nunca publicar | `content/instagram/`, `data/state/instagram.json` |
| Imagem de topo das notícias | `python -m fluxo article-image --slug …` (`fluxo/cli.py`) com `fluxo/instagram/images.py`, só depois de aprovar | `content/media/AAAAMMDD-<slug>.jpg`, campo `image` do artigo |
| Monitorização | `data/runs/AAAA-MM.jsonl`, `docs/ESTADO.md`, `docs/ESTADO-FONTES.md`, avisos (issues) | repositório |

## Manchetes diárias e escolha (desde 03/12/2026)

```
06:15 diário ─ recolha + peças de dados (publicam-se) ──────────────────────────────┐
08:30 email ─ notify-suggestions → data/sugestoes/AAAA-MM-DD.json → email           │
        └─ «Escolher» → /escolher/ → Apps Script → escolher.yml (redige só o texto) │
             ├─ até 27/12: PR revisao/escolha-… + email de validação                │
             │     └─ «Aprovar» → /aprovar/ → Apps Script → aprovar.yml (merge) ─┐  │
             └─ depois de 27/12: publica se validar ─────────────────────────────┤  │
                                                                                   ▼  ▼
                         instagram.yml (slugs): article-image → site → carrossel → Instagram
09:40 instagram.yml sem slugs: recuperação (artigos já no site sem carrossel)
12:00 reserva (seg–sex): escolher.yml --reserve se nada foi escolhido
```

Código: `fluxo/themes.py` (lugares PT/UE), `fluxo/suggest.py` (seleção, tradução, ligações), `fluxo/choose.py`
(redação da escolha, registo, reserva), `fluxo/sourcetext.py` (página ou feed oficial), `fluxo/labels.py`
(avisos de IA), `fluxo/notify.py` (emails).

## Regras que o código garante

1. Uma fonte em baixo nunca para a recolha das outras; a falha fica registada.
2. `robots.txt` é respeitado em todas as páginas; as APIs oficiais de dados são usadas com chave própria.
3. Nenhum artigo sai sem: fonte com ligação, texto da fonte recuperado (≥ 200 caracteres), todos os números presentes na fonte, nenhuma sequência de 12 palavras copiada, factos com evidência literal, título e corpo dentro dos limites, e sem repetir um artigo dos últimos 30 dias.
4. Sem chave de IA, o sistema continua: publica peças de dados e não publica notícias.
5. Avisos de IA no mínimo legal (AI Act, art. 50.º, n.º 4; decisão de 03/12/2026; `fluxo/labels.py`): texto revisto
   pelo Pedro (pull request aprovado) não leva aviso; texto publicado sem revisão leva uma linha curta (na linha da data
   no site; na capa, em letra pequena, e na legenda do Instagram). As imagens são ilustrações, sem aviso visível, com
   metadados IPTC. O texto dos diapositivos é sempre escrito pelo código, nunca pelo modelo de imagem. Diapositivos sem
   contador e sem endereço; o último diz «Ligação na bio».
6. Notícias só de Portugal ou da UE (`policy.require_pt_eu`, 03/12/2026). Os termos de geografia contam no início de
   uma palavra e as siglas («UE», «EU», «REN») só em maiúsculas e como palavra inteira.
7. Uma notícia por manchete escolhida (pode escolher várias); a reserva das 12:00 só redige se nada foi escolhido. No modo
   antigo (`policy.daily_suggestions: false`): no máximo 1 notícia por dia e 6 pedidos de IA por execução (configurável).
8. Escolher duas vezes a mesma manchete não a redige de novo; aprovar X publica X no site e no Instagram e nunca outra;
   nenhuma imagem é gerada antes de aprovar.

## Decisões e alternativas

- **GitHub Pages em vez de WordPress/Blogger:** domínio próprio, controlo de SEO, publicação por commit e alojamento das imagens que a API do Instagram exige. O Cloudflare Pages é a saída se o site passar a ter receitas (as Pages não podem servir um negócio online).
- **Ficheiros em vez de base de dados:** histórico completo no git, cópia de segurança com um `git clone`, nenhum serviço extra.
- **Pull request como fila de revisão:** gratuito, com notificação por email e aprovação no telemóvel (app GitHub).
- **Imagens do Instagram na Cloudflare Workers AI:** único serviço com quota diária gratuita que chega para um carrossel (10 000 neurons/dia; ≈ 100 por imagem). Os modelos de imagem da Gemini não têm plano gratuito; a Hugging Face dá 0,10 USD/mês; a Pollinations anónima é limitada e sem garantias. Estilo de ilustração editorial (não fotorrealista) para não passar por fotografia de um local ou entidade real (AI Act, art. 50.º, n.º 4).
- **IA intercambiável:** o GitHub Models foi retirado em 30/07/2026; a cadeia aceita Gemini e qualquer API compatível com OpenAI (Mistral, Groq, OpenRouter) através de segredos, sem alterar código.
