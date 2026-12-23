"""Redação de notícias com IA, ancorada no texto da fonte."""
from __future__ import annotations

from typing import Any, Callable, Mapping
from urllib.parse import urlsplit

import requests

from ..article_types import classify, classify_text, structure
from ..llm import generate_json
from ..models import Draft, Source

SYSTEM = """És o editor do Fluxo Energético, publicação digital sobre energia em Portugal e na União Europeia.
Escreves em português europeu (norma de Portugal, Acordo Ortográfico de 1990), com rigor técnico e linguagem clara.
Regras obrigatórias:
1. Usa APENAS factos que estejam no TEXTO DA FONTE. Não acrescentes números, datas, nomes ou citações que não estejam lá.
2. Escreve com palavras tuas. Nunca copies mais de 8 palavras seguidas da fonte.
3. Cada número que escreveres tem de aparecer na fonte com o mesmo valor (podes arredondar a 1 casa decimal).
4. Nenhuma afirmação de relevância, causa ou consequência sem fonte que a sustente. A secção "Porque importa para
   Portugal e a UE" NÃO é obrigatória: só a escreves se a fonte sustentar a afirmação, e então atribui-a
   expressamente a quem a faz ("segundo…", "de acordo com…", "a ERSE considera…"). Se o resultado, a comparação e o
   contexto já estiverem explicados, termina sem essa secção. Nunca inventes causas, impactos ou intenções para
   preencher uma estrutura, e nunca feches com fórmulas do tipo "demonstra o compromisso com a sustentabilidade".
5. Não uses adjetivos sensacionalistas. O título nasce do facto lido na fonte, nunca do ângulo de uma manchete alheia.
6. Não troques previsão por observação, anúncio por realização, proposta ou parecer por decisão, nem percentagem por
   pontos percentuais. Uma proposta não está em vigor; um parecer não é uma decisão.
7. Quando a fonte dá um valor observado e um valor corrigido do mesmo indicador, apresenta os dois e diz o que a
   correção cobre. Não atribuas efeitos separadamente a fatores que a fonte corrige em conjunto, nem classifiques o
   resultado como habitual ou invulgar sem uma série que o sustente.
8. Não compares indicadores de universos diferentes (produção e consumo; Portugal e Portugal continental; UE e zona
   euro; mercado regulado e liberalizado; tarifa de acesso e preço final). Não formam série nem variação.
Responde só com JSON válido."""

PROMPT = """FONTE: {institution} — {source_name}
URL: {url}
DATA DA FONTE: {published}
TÍTULO ORIGINAL: {title}

TEXTO DA FONTE:
\"\"\"
{text}
\"\"\"

Produz um JSON com estas chaves:
- "title": título informativo em português, 40 a 100 caracteres;
- "lead": uma frase de 20 a 45 palavras com o essencial;
- "body_markdown": até 450 palavras em Markdown. {body_rules} Esta peça é do tipo «{article_type}» e as suas secções
  obrigatórias são: {structure}
  No parágrafo em que apresentares o dado ou a afirmação principal PELA PRIMEIRA VEZ, liga a fonte com o nome da
  entidade visível no texto, exatamente assim: [Nome da entidade]({url}). O endereço tem de ser esse, tal e qual, e a
  ligação tem de estar no corpo — não basta a lista de fontes no fim. Exemplo: "Segundo os dados da
  [U.S. Energy Information Administration (EIA)]({url}), o Brent fechou em 83,33 dólares por barril."
  Acrescenta "## Porque importa para Portugal e a UE" APENAS se a fonte sustentar essa relevância e se a atribuíres
  expressamente a quem a afirma; na dúvida, não escrevas essa secção;
- "key_points": lista de 3 a 5 frases curtas;
- "category": uma de {categories};
- "tags": até 5 etiquetas em minúsculas;
- "facts": 2 a 5 objetos {{"claim": "afirmação do teu texto", "evidence": "excerto LITERAL da fonte, com 6 a 30 palavras, que a prova"}};
- "event_date": data do ATO que a fonte divulga — a data do documento, da decisão ou da divulgação (AAAA-MM-DD);
  null se a fonte não a indicar. NÃO é o período a que os dados se referem: num destaque do INE divulgado a 14 de
  dezembro com dados de outubro, "event_date" é 2026-12-14 e "period" é "outubro de 2026";
- "period": período a que os dados ou a decisão SE REFEREM, como a fonte o escreve ("novembro de 2026", "janeiro a
  novembro de 2026", "3.º trimestre de 2026", "2024"); null se a fonte não indicar nenhum. NÃO é a data de divulgação,
  NÃO é o ano-base de uma meta e NÃO é o prazo de um objetivo: para uma meta de 25% até 2035 com base em 2020, o
  período é o da decisão que a fixa, não "2020" nem "2035";
- "change": o que torna isto novo — "novo período", "revisão de dados", "nova fase de um processo" ou
  "desenvolvimento posterior a um ato anterior". Se o documento principal for anterior a duas semanas, só podes usar
  "desenvolvimento posterior a um ato anterior", e tens de nomear e datar esse desenvolvimento no corpo;
- "comparacao": numa frase, a comparação ou decomposição que muda a interpretação; null se não houver;
- "nao_se_pode_concluir": numa frase, o que a evidência NÃO permite concluir;
- "diferenca_face_ao_publicado": numa frase, o que esta peça acrescenta a quem já acompanha o assunto; null se não
  souberes;
- "questao_aberta": numa frase, o que fica por saber e justificaria voltar ao assunto; null se não houver;
- "data_status": estatuto do que escreves — "observado", "provisório", "estimativa", "revisto", "definitivo",
  "previsão", "cenário", "meta" ou null se não se aplicar;
- "visual": especificação do visual que ajuda a compreender a informação, ou null se os dados não o permitirem.
  {{"tipo": "composicao"|"comparacao"|"cartao"|"antes_depois"|"cronologia", "pergunta": "a que responde",
  "unidade": "%", "universo": "a que se refere", "periodo": "período dos dados", "fonte": "entidade",
  "ressalva": "limite essencial", "valores": [{{"rotulo": "...", "valor": 66}}]}}.
  "composicao" quando as parcelas somam um total; "comparacao" para comparar universos comparáveis; "cartao" para
  poucos valores confirmados; "antes_depois" e "cronologia" quando o que muda é uma regra — nesses dois usa
  "cabecalho" e "linhas" (listas de texto) em vez de "valores". TODOS os valores têm de estar no TEXTO DA FONTE com
  o mesmo valor. Nunca inventes um valor, um ponto em falta ou uma série para completar um gráfico: se os dados não
  chegarem, devolve null. Uma decisão sem série estatística pede "antes_depois" ou "cronologia", nunca um gráfico;
- "suitable": false se a fonte não tiver informação suficiente para um artigo rigoroso, senão true;
- "reason": se "suitable" for false, uma frase curta a explicar porquê; senão null."""


def body_rules(editorial: dict[str, Any]) -> str:
    """Limites do corpo ditos à IA antes de escrever, lidos da mesma configuração que a validação usa."""
    n = editorial["validation"]["news"]
    return (f"O normal são 180 palavras ou mais ({n['context_below_chars']} caracteres no mínimo). Se a fonte for curta "
            f"ou tabular, podes ficar entre {n['min_body_chars']} e {n['context_below_chars']} caracteres, mas então a "
            f"peça tem de incluir \"## Contexto\" com pelo menos {n['min_context_chars']} caracteres: comparação, "
            "período, universo ou enquadramento que estejam na fonte. Nunca acrescentes o que a fonte não diz para "
            "chegar a um tamanho.")


def _opt(value: Any) -> str | None:
    text = str(value).strip() if value is not None else ""
    return text or None


def source_label(source: Source) -> str:
    if source.name.lower().startswith(source.institution.lower()):
        return source.name
    return f"{source.institution} — {source.name}"


def _registrable(url: str) -> str:
    """Domínio comparável de um endereço ("www.apren.pt/noticias" → "apren.pt")."""
    host = (urlsplit(url).hostname or "").lower().removeprefix("www.")
    parts = host.split(".")
    return ".".join(parts[-2:]) if len(parts) >= 2 else host


def document_label(source: Source, url: str) -> tuple[str, str | None]:
    """(rótulo do documento consultado, canal de descoberta).

    O rótulo identifica o documento que foi efetivamente lido. Vários feeds oficiais reencaminham para peças de
    imprensa: nesse caso o rótulo nomeia o sítio da ligação e a instituição fica como canal de descoberta, em vez de
    aparecer como origem de um artigo que não é dela (linha editorial, secção 6)."""
    site, document = _registrable(source.url), _registrable(url)
    if not document or site == document:
        return source_label(source), None
    return document, source_label(source)


class Refused(Exception):
    """A IA respondeu, mas recusou o item ou devolveu um texto incompleto: rejeita-se este item e segue-se."""


def draft_news(item: dict[str, Any], source: Source, source_text: str, editorial: dict[str, Any],
               env: Mapping[str, str] | None = None, post: Callable = requests.post) -> Draft | None:
    """Devolve o rascunho; None se nenhum fornecedor respondeu; levanta Refused se a resposta não serve."""
    # O tipo tem de ser conhecido ANTES de escrever, para escolher a estrutura (§9.3). Aqui só há o item e o
    # texto da fonte, por isso é uma previsão; o tipo que fica na peça é recalculado do que a IA escreveu.
    previsto = classify_text(item["title"], source_text[:4000], editorial)
    prompt = PROMPT.format(institution=source.institution, source_name=source.name, url=item["url"],
                           published=item.get("published") or "não indicada", title=item["title"],
                           text=source_text[:12000], categories=", ".join(editorial["categories"]),
                           article_type=previsto, structure=structure(previsto, editorial),
                           body_rules=body_rules(editorial))
    data = generate_json(SYSTEM, prompt, editorial["llm"], env=env, post=post)
    if not data:
        return None
    if not data.get("suitable", True):
        raise Refused("IA considerou o item inadequado: " + str(data.get("reason") or "sem motivo indicado")[:200])
    required = ("title", "lead", "body_markdown", "key_points", "category", "facts")
    missing = [k for k in required if k not in data]
    if missing:
        raise Refused("resposta da IA incompleta (faltam: " + ", ".join(missing) + ")")
    label, channel = document_label(source, item["url"])
    entry = {"name": label, "url": item["url"], "date": (item.get("published") or "")[:10]}
    if channel:
        entry["channel"] = channel
    draft = Draft(kind="noticia", title=str(data["title"]).strip(), lead=str(data["lead"]).strip(),
                  body=str(data["body_markdown"]).strip(), category=str(data["category"]).strip(),
                  key_points=[str(k).strip() for k in data["key_points"]][:5],
                  tags=[str(t).strip().lower() for t in data.get("tags", [])][:5],
                  sources=[entry],
                  facts=[{"claim": str(f.get("claim", "")), "evidence": str(f.get("evidence", ""))}
                         for f in data["facts"] if isinstance(f, dict)],
                  ai={"used": True, "provider": data["_provider"], "model": data["_model"], "reviewed": False,
                      "article_type_previsto": previsto},
                  event_date=data.get("event_date") or None,
                  visual=data.get("visual") if isinstance(data.get("visual"), dict) else None,
                  change=_opt(data.get("change")), comparison=_opt(data.get("comparacao")),
                  not_concluded=_opt(data.get("nao_se_pode_concluir")),
                  difference=_opt(data.get("diferenca_face_ao_publicado")),
                  open_question=_opt(data.get("questao_aberta")),
                  period=(str(data.get("period")).strip() or None) if data.get("period") else None,
                  data_status=(str(data.get("data_status")).strip() or None) if data.get("data_status") else None)
    draft.article_type = classify(draft, editorial)
    return draft


REVISE_PROMPT = """O teu rascunho para o Fluxo Energético foi recusado pela verificação automática. Corrige SÓ o que
está indicado e mantém o resto igual (secções, factos, números, tom). Escreve em português europeu.

PROBLEMAS:
{problems}

{copied}RASCUNHO ATUAL (JSON):
{draft}

TEXTO DA FONTE:
\"\"\"
{text}
\"\"\"

Responde com o mesmo JSON corrigido: "title", "lead", "body_markdown", "key_points" e "facts" (cada facto com
"claim" e "evidence"; "evidence" tem de ser um excerto LITERAL da fonte, com 6 a 30 palavras). Se um dos problemas
for de significado, corrige também o campo respetivo e devolve-o: "period" (o período a que os dados SE REFEREM,
como a fonte o escreve), "data_status", "event_date" (a data do ato ou da divulgação, nunca o período medido) e
"change". O corpo tem de ter entre {min_body} e {max_body} caracteres. {body_rules} Regras: nenhuma sequência de 9 ou mais
palavras igual à fonte (nomes longos de instituições contam: abrevia ou reformula, por exemplo «o centro de
formação» em vez do nome completo, ou usa a sigla); cada número tem de existir na fonte com o mesmo valor; e o
parágrafo onde o dado principal aparece pela primeira vez leva a ligação à fonte, com o nome da entidade visível,
exatamente assim: [Nome da entidade]({url})."""


def revise_news(draft: Draft, source_text: str, problems: list[str], copied: list[str], editorial: dict[str, Any],
                env: Mapping[str, str] | None = None, post: Callable = requests.post) -> Draft | None:
    """Pede à IA que corrija um rascunho recusado (excertos copiados, números, tamanho, evidências).
    Devolve o rascunho corrigido (mesma fonte, mesmos metadados) ou None se a IA não responder."""
    # Os campos de significado (período, estatuto, data do ato, novidade) vão no rascunho e podem voltar corrigidos:
    # sem eles, as verificações de 07/12/2026 eram irreparáveis — a reescrita devolvia sempre o mesmo valor.
    current = {"title": draft.title, "lead": draft.lead, "body_markdown": draft.body, "key_points": draft.key_points,
               "facts": draft.facts, "period": draft.period, "data_status": draft.data_status,
               "event_date": draft.event_date, "change": draft.change}
    lines = "\n".join(f"- {p}" for p in problems)
    cp = ("TRECHOS COPIADOS DA FONTE (em minúsculas e sem acentos; reescreve as frases que os contêm com outras "
          "palavras):\n" + "\n".join(f"- «{c}»" for c in copied) + "\n\n") if copied else ""
    import json as _json
    limites = editorial["validation"]["data" if draft.kind == "dados" else "news"]
    url = (draft.sources[0].get("url") if draft.sources else "") or ""
    prompt = REVISE_PROMPT.format(problems=lines, copied=cp, url=url,
                                  draft=_json.dumps(current, ensure_ascii=False),
                                  text=source_text[:12000], min_body=limites["min_body_chars"],
                                  max_body=limites["max_body_chars"], body_rules=body_rules(editorial))
    data = generate_json(SYSTEM, prompt, editorial["llm"], env=env, post=post)
    if not data or not all(k in data for k in ("title", "lead", "body_markdown", "key_points")):
        return None
    from dataclasses import replace

    facts = [{"claim": str(f.get("claim", "")), "evidence": str(f.get("evidence", ""))}
             for f in data.get("facts", []) if isinstance(f, dict)] or draft.facts
    def _campo(nome: str, atual):
        """Um campo de significado só muda se a IA o devolver; ausente, mantém-se o do rascunho."""
        if nome not in data:
            return atual
        valor = data[nome]
        return str(valor).strip() if valor not in (None, "") else None

    return replace(draft, title=str(data["title"]).strip(), lead=str(data["lead"]).strip(),
                   body=str(data["body_markdown"]).strip(),
                   key_points=[str(k).strip() for k in data["key_points"]][:5], facts=facts,
                   period=_campo("period", draft.period), data_status=_campo("data_status", draft.data_status),
                   event_date=_campo("event_date", draft.event_date), change=_campo("change", draft.change))
