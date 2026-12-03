"""Corpo do pedido de revisão (lido pelo proprietário no telemóvel). Aceita o resumo do diário ({"review": [...]})
ou o resultado de uma escolha (out/choice.json)."""
import json
import sys

s = json.load(open(sys.argv[1], encoding="utf-8"))
items = s.get("review") if isinstance(s.get("review"), list) else [s]
print("Rascunho para validar. Para publicar: rever o texto e as fontes e aprovar (botão do email ou *Merge*). "
      "Para rejeitar: fechar o pedido.\n")
for r in items:
    print(f"- **{r['title']}** — pontuação {r.get('score', '—')}; fonte: {r.get('source', 'dados oficiais')}")
print("\n**Antes de aprovar, confirmar:**")
print("- [ ] Os números e datas batem certo com a fonte original")
print("- [ ] Não há conclusões que a fonte não sustente")
print("- [ ] O título não exagera")
print("\nAo aprovar: publica-se no site, gera-se a imagem do tema e o carrossel desta notícia sai no Instagram. "
      "Revista por ti, a notícia não leva aviso de IA (AI Act, art. 50.º, n.º 4).")
