#!/usr/bin/env bash
# Abre um pedido de revisão com o rascunho da manchete escolhida (drafts/content) e escreve o número em stdout.
# Uso: abrir_revisao.sh <choice.json> (ramo revisao/escolha-<dia>-<n>). Volta a main no fim. Cada envio tenta 3 vezes (o GitHub recusa de
# vez em quando um envio sem motivo, como a 19/11).
set -euo pipefail
CHOICE="$1"
REPO="${GITHUB_REPOSITORY:?}"; OWNER="${GITHUB_REPOSITORY_OWNER:-${REPO%%/*}}"
TITLE=$(python -c 'import json,sys;print(json.load(open(sys.argv[1]))["title"])' "$CHOICE")
DAY=$(python -c 'import json,sys;print(json.load(open(sys.argv[1]))["day"])' "$CHOICE")
N=$(python -c 'import json,sys;print(json.load(open(sys.argv[1]))["n"])' "$CHOICE")
BR="revisao/escolha-$DAY-$N"
git fetch -q origin main
git switch -q -C "$BR" origin/main
cp -r drafts/content/. content/
git add content
git commit -q -m "rascunho para revisão: $TITLE" >&2
pushed=""
for i in 1 2 3; do
  git push -q -u origin "$BR" >&2 && pushed=1 && break
  echo "::warning::Envio do ramo $BR falhou (tentativa $i de 3)" >&2; [ "$i" -lt 3 ] && sleep $((i * 20))
done
[ -n "$pushed" ] || exit 1
python .github/scripts/pr_body.py "$CHOICE" > out/pr.md
num=""
for i in 1 2 3; do
  num=$(gh api "repos/$REPO/pulls?head=$OWNER:$BR&state=open" --jq '.[0].number // empty' 2>/dev/null || true)
  [ -n "$num" ] && break
  gh pr create --base main --head "$BR" --title "Revisão $DAY — $TITLE" --body-file out/pr.md >&2 || true
  num=$(gh api "repos/$REPO/pulls?head=$OWNER:$BR&state=open" --jq '.[0].number // empty' 2>/dev/null || true)
  [ -n "$num" ] && break
  echo "::warning::Abertura do pedido de revisão falhou (tentativa $i de 3)" >&2; [ "$i" -lt 3 ] && sleep $((i * 20))
done
git switch -q main 2>/dev/null || git switch -q -C main origin/main
[ -n "$num" ] || exit 1
echo "$num"
