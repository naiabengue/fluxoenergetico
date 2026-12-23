# Manual de manutenção

Este manual cobre a primeira configuração e todas as tarefas de manutenção. Não é preciso instalar nada no computador: tudo se faz no site do GitHub ou na app GitHub do telemóvel.

## 1. Primeira configuração (uma vez, cerca de 1 hora)

O site é editado pela Naiabengue e vive no domínio já existente `naiabengue.com`, sem comprar domínio novo:

| Repositório (conta GitHub `naiabengue`) | O que serve | Endereço |
| --- | --- | --- |
| `naiabengue/naiabengue.github.io` | página simples da Naiabengue; é o dono do domínio (ficheiro `CNAME` com `naiabengue.com`) | https://naiabengue.com/ |
| `naiabengue/fluxoenergetico` (este) | o pipeline e o site do Fluxo Energético | https://naiabengue.com/fluxoenergetico/news/ |

O GitHub Pages serve os repositórios de projeto de uma conta debaixo do domínio do site de utilizador dessa conta, por isso este repositório **não** tem `CNAME` (`domain: ""` em `config/site.yaml`). O site é gerado na subpasta `news` e a raiz `/fluxoenergetico/` redireciona para lá.

### 1.1 Repositórios
1. Com a conta GitHub `naiabengue`, criar dois repositórios **públicos**: `naiabengue.github.io` e `fluxoenergetico`. Repositório público é obrigatório para o GitHub Pages e dá minutos de Actions ilimitados no plano gratuito.
2. Enviar o conteúdo de cada pasta para o repositório respetivo (ou pedir ao Claude para o fazer, ligando os repositórios à sessão).
3. Em **ambos**: *Settings → Pages → Build and deployment → Source*. No `naiabengue.github.io`: **Deploy from a branch**, `main`, pasta `/ (root)`. No `fluxoenergetico`: **GitHub Actions**.
4. No `fluxoenergetico`: *Settings → Actions → General → Workflow permissions:* **Read and write permissions** e ativar **Allow GitHub Actions to create and approve pull requests**.

### 1.2 Domínio naiabengue.com (Hostinger)
1. Em hPanel → *Domínios → naiabengue.com → DNS / Nameservers*, apagar os registos de estacionamento (os **A** e **CNAME** de `@` e `www` que apontam para a página «parked» da Hostinger). Não mexer em registos **MX** ou **TXT** de email, se existirem.
2. Criar os registos do GitHub Pages:
   - `@`: quatro registos **A** para `185.199.108.153`, `185.199.109.153`, `185.199.110.153` e `185.199.111.153`;
   - `www`: registo **CNAME** para `naiabengue.github.io`.
3. No repositório `naiabengue.github.io`: *Settings → Pages → Custom domain* = `naiabengue.com` → *Save*. Quando o certificado estiver emitido (minutos a algumas horas), ativar **Enforce HTTPS**.
4. Recomendado: verificar o domínio em *Settings (da conta) → Pages → Add a domain*, com o registo **TXT** que o GitHub indicar. Evita que outra conta use o domínio.
5. Confirmar: https://naiabengue.com/ mostra a página da Naiabengue e https://naiabengue.com/fluxoenergetico/news/ mostra o Fluxo Energético (depois do primeiro *Publicar site*).

### 1.3 Chaves gratuitas (no `fluxoenergetico`: Settings → Secrets and variables → Actions)
As contas dos serviços de dados e IA ficam em nome de `naiabengue@gmail.com`.

| Segredo | Para quê | Onde obter | Obrigatório |
| --- | --- | --- | --- |
| `EIA_API_KEY` | Peça "Brent e câmbio" | registo gratuito em eia.gov/opendata | Recomendado |
| `AGSI_API_KEY` | Peça "Armazenamento de gás" | conta gratuita em agsi.gie.eu | Recomendado |
| `GEMINI_API_KEY` | Redação de notícias | aistudio.google.com/apikey, num projeto **sem faturação ativa** (assim nunca há cobrança) | Opcional |
| `LLM_API_KEY` + variáveis `LLM_BASE_URL`, `LLM_MODEL` | IA de reserva (ex.: Mistral) | console.mistral.ai; o plano gratuito pode exigir telemóvel e usar os pedidos para treino | Opcional |
| `CF_ACCOUNT_ID`, `CF_API_TOKEN` | Imagens do carrossel geradas por IA consoante o tema | conta gratuita em dash.cloudflare.com (naiabengue@gmail.com) → *AI → Workers AI → Use REST API*: copiar o *Account ID* e criar o token com o modelo *Workers AI* (permissões *Workers AI – Read* e *Edit*). Não ativar o plano Workers Paid | Opcional |
| `IG_ACCESS_TOKEN`, `IG_USER_ID` | Publicar no Instagram pela API | ver 1.5 | Recomendado |
| `EXCLUDED_KEYWORDS` | Termos que nunca podem ser notícia (separados por `;`). Em segredo porque o repositório é público | definidos pelo proprietário | **Obrigatório**: sem ele, o diário, as manchetes e a escolha param |
| `REVIEW_EMAIL_CC` | Cópia dos emails de revisão (vários: separados por vírgula) | endereço pessoal do proprietário | Recomendado |
| `GH_PAT` | Renovar o token do Instagram todos os meses (só no «login do Instagram»; o login unificado não precisa) | token *fine-grained* só deste repositório, permissão *Secrets: read and write* | Não necessário |

Sem nenhuma chave de IA, o sistema publica as peças de dados e não publica notícias. Sem `CF_*`, os diapositivos do carrossel são tipográficos.

### 1.4 Identificação e independência
`config/site.yaml` tem a entidade responsável (`publisher`: nome, firma, NIPC e sede; dever de identificação do prestador, DL 7/2004, art. 10.º), o contacto público (`contact`, institucional e separado da identificação) e a nota de independência (`disclaimer`), mostrada no rodapé e em «Sobre». Os campos legais de `publisher` só se preenchem a partir de documento confirmado: `identification_gaps()` em `fluxo/site/build.py` diz o que falta. Os termos do segredo `EXCLUDED_KEYWORDS` (1.3) nunca entram na recolha editorial. O registo na ERC fica para tratar depois do lançamento.

### 1.5 Instagram (modo automático pela API)
Configurado a 17/11/2026 com o **login unificado**, a única opção que a Meta oferece às apps novas.
1. @fluxoenergetico.pt é uma conta profissional (*Empresa*, categoria «Site de notícias», categoria escondida no perfil). Não é preciso página do Facebook.
2. App da Meta **Fluxo Energetico Publicador** (developers.facebook.com, conta de programador do proprietário), caso de uso *Gerenciar mensagens e conteúdo no Instagram*, ligada ao portfólio empresarial «Pedro». Configuração *API do Instagram (login unificado)*: token de utilizador de sistema, **não expira**.
3. Em *Funções do app*, @fluxoenergetico.pt tem a função *Testador do Instagram* (convite aceite em Instagram → Definições → Apps e sites → Convites de teste). O acesso padrão chega para publicar na própria conta; não é preciso revisão da app.
4. Token: *Casos de uso → Personalizar → API setup with Unified login → 2. Gerar tokens de acesso → Gerar token* (abre uma janela da Meta; tem de ser o proprietário a clicar). Guardar como segredo `IG_ACCESS_TOKEN`. O ID da conta (`IG_USER_ID`) aparece na mesma tabela por baixo do nome.
5. Confirmar com o workflow manual **Verificar Instagram** (não publica nada; deve dizer «Token válido para a conta @fluxoenergetico.pt»). Depois mudar `instagram.auto_publish` para `true` em `config/editorial.yaml`.
6. O código chama `graph.facebook.com` (`instagram.login: unified`). O workflow *Renovar token do Instagram* não faz nada neste modo. Se um dia a app for trocada por uma com «login do Instagram», pôr `instagram.login: instagram`: passa a usar `graph.instagram.com` e a renovar o token de 60 dias (requer `GH_PAT`).
7. Se o token deixar de funcionar (palavra-passe alterada, app removida, testador retirado), gerar um novo no passo 4 e substituir o segredo.

As imagens do carrossel são servidas pelo próprio site (`https://naiabengue.com/fluxoenergetico/news/instagram/...`), que é o endereço público que a API do Instagram vai buscar. O ecrã da Meta muda com frequência: se os nomes dos menus forem outros, seguir a documentação oficial da API do Instagram com login unificado.

**Estilo (misto):** capa com o título como gancho e indicação para deslizar; miolo sóbrio com um ponto-chave por imagem; último diapositivo com «Guarda e partilha» e «Ligação na bio» (o endereço vai na legenda). A legenda tem no máximo 3 emojis (gancho, apelo a guardar e comentar, ligação), fontes, a ligação do site e até 8 hashtags. Textos e emojis em `instagram` no `config/editorial.yaml`. **Imagens consoante o tema (`instagram.ai_images`):** com `CF_*` configurado, a capa e cada ponto-chave levam uma imagem gerada por IA (Cloudflare Workers AI; `model: flux-1-schnell` ou `flux-2-klein-4b`). A IA de texto (`llm`) lê o artigo e descreve uma cena concreta por diapositivo, em inglês, sem pessoas, texto, números, logótipos, bandeiras, mapas nem nomes reais; sem IA de texto, usa cenas fixas por categoria e palavras-chave. Depois vê cada imagem e recusa as que tenham letras, pessoas, bandeiras, logótipos ou mapas (nova tentativa com outra semente; `max_attempts`). Sem imagem válida, o diapositivo fica tipográfico: nunca bloqueia a publicação. O texto é sempre escrito pelo código (acentos e números exatos). Nas peças de dados entra também um diapositivo com o gráfico real («Em gráfico»). Cada imagem é identificada nos metadados IPTC do JPEG (*compositeWithTrainedAlgorithmicMedia*, que a Meta lê); desde 03/12/2026 não há selo visível (são ilustrações, não «deep fakes»). Os diapositivos não têm contador nem endereço; o último diz «Ligação na bio». Aviso de IA só em notícias publicadas sem revisão: «Texto gerado com IA» na capa, em letra pequena, e uma linha na legenda (`fluxo/labels.py`). `slides: cover` volta a pôr imagem só na capa; `enabled: false` desliga tudo.

**Imagem de topo nas notícias do site (`article_images`, desde 27/11/2026; desde 03/12/2026 só depois de aprovar):** `python -m fluxo article-image --slug …`, no início de `instagram.yml` lançado pela aprovação (ou pela publicação, depois de 01/03), gera uma imagem do tema antes de o site ser publicado (mesmo modelo, cenas e verificação do carrossel; até `max_attempts` + 1 tentativas). Fica em `content/media/AAAAMMDD-<slug>.jpg`, com metadados IPTC *trainedAlgorithmicMedia*, aparece no topo do artigo (sem legenda visível desde 03/12/2026; metadados IPTC e texto alternativo) e serve de `og:image`. O email de validação não traz imagem (ainda não existe). O carrossel usa-a como capa (não gera outra). Peças de dados ficam sem imagem (já têm o gráfico real). Sem `CF_*`, ou se falhar, a notícia sai sem imagem: nunca a bloqueia.

**Testar sem publicar:** workflow manual **Instagram — teste de imagens** (escolher artigo e modelo; «ambos» compara FLUX.1 [schnell] e FLUX.2 [klein] 4B). As imagens ficam no artefacto `carrossel-teste` e no ramo `teste/carrossel-ia` (`folha.jpg` mostra o carrossel inteiro; `imagens.json` tem as cenas e o registo). Só corre à mão (gasta a mesma quota da produção: evitar testes nas 24 h antes das 09:40). Em linha de comandos: `python -m fluxo instagram-preview --slug <slug> --model flux-2-klein-4b --out out/teste`.

**Modo manual (se a API não estiver configurada):** todos os dias (`instagram.weekdays`) o sistema prepara o carrossel (imagens 1080×1350 e `legenda.txt` em `content/instagram/`) e abre um aviso no GitHub. Para publicar: descarregar as imagens, abrir o Meta Business Suite (ou a app Instagram) → *Criar publicação* → carregar as imagens pela ordem → colar a legenda → **Agendar**.

### 1.5.1 Email das 8h30: manchetes do dia e notícias por validar (desde 03/12/2026)
O workflow **Email de revisão**, lançado às 8h30 pelo relógio externo (1.5.2), corre `python -m fluxo notify-suggestions`: escolhe até 6 manchetes **só de Portugal e da UE** — Energia · Portugal (2), Energia · UE (2), Economia da energia · Portugal, Economia da energia · UE (`suggestions.slots`) — entre os itens dos últimos 7 dias ainda não tratados cujo texto da fonte se lê (≥ 600 caracteres; se a página não abrir, serve o texto completo do feed oficial). Uma chamada de IA traduz os títulos (sem IA ficam os originais). Grava `data/sugestoes/AAAA-MM-DD.json` (com o SHA-256 dos códigos das ligações, nunca os códigos) e **só depois** envia o email. Cada manchete tem o botão **Escolher** (1.5.4). Até `policy.review_email_until` (01/03/2027), o mesmo email mostra também as notícias à espera de validação, com **Aprovar e publicar**, **Modificar** e **Rejeitar** (1.5.3); na última semana avisa que o prazo está a acabar. Um email por dia (a caixa *teste* força outro). Sem manchetes nem notícias por validar: aviso «sem manchetes hoje» nos dias úteis; ao fim de semana, nada. A EIA e os avisos «Dataset: updated data» do Eurostat nunca são manchetes; o que não é de Portugal nem da UE também não (`policy.require_pt_eu`). O email vai para o segredo `REVIEW_EMAIL_TO` e, em cópia, para o segredo `REVIEW_EMAIL_CC`.
Segredos: `SMTP_USER` (naiabengue@gmail.com), `SMTP_PASSWORD` (palavra-passe de app do Google: myaccount.google.com/apppasswords, exige verificação em dois passos) e `REVIEW_EMAIL_TO` (destino; fica em segredo porque o repositório é público). Para testar: *Actions → Email de revisão → Run workflow* com a caixa *teste* marcada.

### 1.5.2 Relógio externo (Google Apps Script)
Os agendamentos do GitHub Actions chegaram com horas de atraso (17–18/11/2026). Os workflows com hora marcada são lançados pelo projeto Apps Script **Fluxo Energético — relógio** na conta naiabengue@gmail.com (script.google.com), com o código de `apps-script/relogio.gs`. Precisão: ±15 minutos.
- 06:15 diário (recolha e peças de dados; desde 03/12/2026 não redige notícias); 07:15, 07:55 e 11:15 recolhas extra (seg–sex); 08:30 email das manchetes; 09:40 Instagram — **só recuperação** (artigos já no site nos últimos 3 dias sem carrossel: peças de dados e carrosséis que falharam por quota; nunca escolhe por pontuação); 12:00 **reserva** (seg–sex; feriados tratados no código): se nada foi escolhido hoje, redige a melhor manchete de energia e segue o caminho de uma escolha.
- Propriedade do script `GITHUB_TOKEN`: token *fine-grained* do GitHub (conta naiabengue, só `fluxoenergetico`, *Actions: Read and write*). Expira ao fim de 1 ano: criar outro e substituir a propriedade.
- O GitHub mantém só a reserva das 06:23 do diário (o limite diário impede duplicados). Auditoria (domingo) continua no GitHub.
- Se algo falhar, a Google envia email à conta naiabengue com o erro; o registo fica em *Execuções* no editor do Apps Script.

### 1.5.3 Aprovar, modificar ou rejeitar pelo email
- **Email:** em HTML (com versão só de texto). Cada notícia aparece com título, entrada, pontos-chave, texto e fonte, e três botões: **Aprovar e publicar**, **Modificar** e **Rejeitar**. O texto vem do ramo do pedido de revisão (`fluxo/review.py`, `fetch_articles`); se não for possível lê-lo, o email mostra só o título e os botões.
- **Página:** `https://naiabengue.com/fluxoenergetico/news/aprovar/?pr=N&t=CÓDIGO` (`policy.approve_url`; `fluxo/site/templates/aprovar.html`, `fluxo/site/static/aprovar.js`). Os botões do email acrescentam `&acao=aprovar`, `&modo=editar` ou `&acao=rejeitar`. Aprovar e Rejeitar pedem um clique de confirmação na página (abrir a página não altera nada: os antivírus do email abrem as ligações sozinhos). Modificar abre um formulário com título, entrada, pontos-chave (um por linha) e texto (Markdown); **Guardar e publicar** grava as alterações no ramo do pedido e aprova. O cabeçalho do artigo é lido por `fluxo/site/static/frontmatter.js` (testado contra o PyYAML em `tests/test_frontmatter_js.py`); se não o conseguir ler, a página manda editar no GitHub. Tem `noindex` e não entra no sitemap.
- **Código:** cada email gera, por pedido de revisão, um código aleatório que só existe nas ligações do email; no pedido fica apenas o SHA-256 desse código (comentário invisível na descrição). Os códigos dos últimos 20 emails continuam válidos.
- **Caminho da decisão:** a página envia-a, sem cookies, para a aplicação Web do Apps Script (`policy.approve_api`, mesmo projeto do relógio, executa como naiabengue, acesso: qualquer pessoa). O Apps Script confirma o código e lança o workflow *Aprovar notícia* (`aprovar.yml`, ação `aprovar`, `modificar` ou `rejeitar`; as alterações seguem em `edicao`, JSON em base64). O workflow volta a confirmar o código; em `modificar` grava cada artigo alterado no ramo (só título, entrada, pontos-chave e texto; slug, data, fontes e nota de IA ficam iguais; limites: título 10–200, entrada 20–800, texto 200–30 000 caracteres, até 8 pontos-chave). Depois faz *squash merge* (ou comenta e fecha) e apaga o ramo. **Aprovada (desde 03/12/2026):** chama `instagram.yml` com o slug da notícia — gera a imagem do tema (`fluxo article-image`), publica o site, prepara o carrossel **dessa notícia** e publica-o no Instagram. As imagens só se geram depois de aprovar. A página acompanha a execução até «Publicada no site e no Instagram» (pode levar 10 minutos).
- **Porque a página não está no Apps Script:** as páginas do Apps Script dão erro 404 («não é possível abrir o ficheiro») quando o browser tem várias contas Google abertas.
- O merge feito pelo workflow não lança *Publicar site* sozinho (regra do GitHub para o token dos workflows); por isso *Aprovar notícia* chama-o no fim.
- Depois de alterar `relogio.gs`: *Implantar → Nova implantação* (App da Web, executar como eu, qualquer pessoa) e pôr o novo URL `/exec` em `policy.approve_api`; ou *Gerenciar implantações → editar → Versão: nova versão*, que mantém o URL.

### 1.5.4 Escolher uma manchete (desde 03/12/2026)
- **Página:** `https://naiabengue.com/fluxoenergetico/news/escolher/?d=AAAA-MM-DD&n=K&t=CÓDIGO` (`policy.choose_url`; `fluxo/site/templates/escolher.html`, `fluxo/site/static/escolher.js`). Lê o ficheiro do dia na API pública do GitHub, confirma o código e mostra a manchete. Só o clique em **Confirmar e redigir** envia a escolha. `noindex`, fora do sitemap. As ligações valem 3 dias (`policy.choice_link_days`); pode escolher várias.
- **Caminho:** a página envia `{op: "escolher", d, n, t}` ao Apps Script (mesma aplicação Web da aprovação), que confirma o código e lança **Redigir escolhida** (`escolher.yml`, nome da execução `escolher AAAA-MM-DD #K`). O workflow volta a confirmar, lê a fonte e redige **só o texto** (`fluxo choose`). Até 01/03: abre o pedido de revisão `revisao/escolha-AAAA-MM-DD-K` e envia logo o email de validação dessa notícia, com as outras manchetes do dia. Depois de 01/03: se passar a validação automática, publica-a (imagem do tema, site e Instagram via `instagram.yml`) e envia um email curto com a ligação. Se a validação recusar por algo que se corrige (excerto copiado da fonte, números sem correspondência, expressão não permitida, título ou corpo fora dos limites, pontos-chave, evidência, entrada em falta), a IA reescreve só isso, até `validation.max_revisions` vezes (2; desde 03/12/2026, porque uma escolha não tem «candidato seguinte»). Ainda recusada, recusa que não se corrige (p. ex. repetida em 30 dias) ou IA sem resposta: email com o motivo e as outras manchetes (com «IA sem resposta» pode voltar a escolher a mesma). O registo em `data/sugestoes` e `data/state/processed.json` faz-se em ciclo «buscar → reaplicar → enviar», para escolhas seguidas não se perderem.
- **Duplo clique:** a mesma manchete nunca é redigida duas vezes. A página diz «Já escolhida às HH:MM»; se dois pedidos chegarem ao mesmo tempo, o segundo workflow espera pelo primeiro (um grupo de concorrência por manchete) e termina sem erro (`ja-escolhida`).
- **Avisos de IA (`fluxo/labels.py`):** notícia aprovada pelo Pedro, nenhum (AI Act, art. 50.º, n.º 4: revisão humana e responsável editorial). Notícia publicada sem revisão (depois de 01/03, ou a reserva depois dessa data): «Texto gerado com IA» em letra pequena na capa do carrossel, uma linha na legenda e uma linha junto à data no site. Imagens: sem aviso visível; metadados IPTC.
- **Depois de alterar `relogio.gs`** (escolha, estado da escolha, reserva): colar o código no editor, gravar, correr `instalar` (7 acionadores) e *Implantar → Gerenciar implantações → implantação 4 → editar → Versão: nova versão* (o URL mantém-se). Feito a 03/12/2026: versão 5 da implantação, 7 acionadores (com a reserva das 12:00).

### 1.6 Primeiro arranque
1. *Actions → Auditoria das fontes → Run workflow*. Ver `docs/ESTADO-FONTES.md`: fontes com "sem itens" precisam de ajuste do `link_pattern` (secção 3.1).
2. *Actions → Diário → Run workflow*, com `brent_fx,gas_storage` no campo de peças, para ver o primeiro artigo publicado.
3. Abrir https://naiabengue.com/fluxoenergetico/news/ (ou o endereço indicado no passo *deploy* do workflow).

## 2. Operação normal
- **Desde 03/12/2026 a notícia do dia é escolhida no email das 8h30** (1.5.1, 1.5.4). O diário (06:15) só recolhe e faz as peças de dados (segunda: Brent e câmbio — dia em revisão, ver «Peça de mercado» em `docs/ARQUITETURA.md`; quinta: armazenamento de gás), que se publicam sozinhas e vão ao Instagram na recuperação das 9h40. O texto abaixo sobre a notícia automática aplica-se só com `policy.daily_suggestions: false`.
- **Dias úteis em Lisboa (seg–sex, exceto feriados nacionais e 13 de junho):** tem de haver uma notícia. Se nada chegar ao limiar normal (65), o sistema aceita candidatos até `policy.business_day_min_score` (50), sempre com revisão humana, e pode usar até `llm.business_day_max_calls` (10) pedidos de IA. Se de manhã não sair nenhuma, repete às 07:23, 08:03 e 11:23 UTC (só notícias; não repete se já houver). Um dia útil sem notícia fica registado como «Dia útil sem notícia» no registo e em `docs/ESTADO.md`.
- **Notícias redigidas com IA (fase 1):** chegam como pull request "Revisão AAAA-MM-DD — título", um por manchete escolhida (e, até 01/03/2027, no email das 8h30), com um email do GitHub. Forma rápida: botões do email **Aprovar e publicar**, **Modificar** ou **Rejeitar** (1.5.3). No GitHub: *Pull requests* → *Files changed* para ler; para corrigir, editar o ficheiro no próprio pull request e só depois aprovar; **Merge** publica, **Close** rejeita. Rever de verdade: com a revisão, o artigo não leva aviso de IA (AI Act, art. 50.º, n.º 4); sem revisão, leva uma linha junto à data.
- **Domingo:** auditoria das fontes; se alguma fonte ativa falhar, abre um aviso (*Issues*).
- **Instagram (desde 03/12/2026):** cada notícia sai no Instagram logo a seguir à aprovação (ou à publicação, depois de 01/03), com o carrossel dessa notícia. Às 9h40, a recuperação publica o que ficou para trás (peças de dados; carrosséis que falharam por quota), do mais antigo para o mais recente, até `instagram.max_per_run` (2). Para forçar: workflow **Instagram** com «slugs» ou com a caixa «forcar».
- **Não levar um artigo ao Instagram** (fica só no site): `python -m fluxo instagram-skip --slug <slug>[,<slug>] --reason "…"` e *commit* de `data/state/instagram.json`. Fica marcado com o motivo e a data; a recuperação das 9h40 e o workflow com «slugs» passam-no à frente. Um artigo já publicado no Instagram não muda. Usado a 03/12/2026 na notícia do Nevada (EUA).

## 3. Tarefas de manutenção

### 3.1 Atualizar fontes (`config/sources.yaml`)
- **Desativar/ativar:** `enabled: false` / `true`.
- **Feed RSS:** `method: rss` e a lista `feeds`.
- **Página sem feed:** `method: html`, `listing_url` (página que lista as novidades) e `link_pattern` (expressão regular que os endereços dos artigos cumprem). Quando a auditoria indica "sem itens", a coluna *Observações* mostra links candidatos para escrever o padrão.
- **Nova fonte:** copiar um bloco existente, dar um `id` novo, `bee: null` e `extra: true` (fica identificada como fonte adicional).
- Depois de alterar: correr *Auditoria das fontes* para confirmar.

### 3.2 Alterar a frequência
- Hora do diário: `cron` em `.github/workflows/diario.yml` (hora UTC). Instagram: `instagram.yml`. Auditoria: `auditoria.yml`.
- Número de notícias por dia: `policy.max_news_per_day`. Pedidos de IA por execução: `llm.max_calls_per_run`.
- Dia das peças de dados: `data_pieces.<peça>.weekday` (0 = segunda).

### 3.3 Modificar categorias e critérios (`config/editorial.yaml`)
- `categories`: nome e palavras-chave (sem acentos ou com, tanto faz). `core_categories`: o núcleo do lançamento; as restantes perdem `non_core_penalty` pontos.
- `scoring.weights` (somam 100) e `scoring.thresholds` (publicar ≥ 80; rever 65–79).
- `validation`: limites de tamanho, palavras copiadas, expressões proibidas.

### 3.4 Política de publicação
- Passar notícias com IA a publicação automática (fase 2): `policy.auto_publish_news: true`. Recomendado só depois de 4 semanas de revisões sem correções relevantes. Os artigos passam a levar a linha «Texto gerado com IA a partir da fonte indicada.» junto à data.

### 3.5 Corrigir ou retirar um artigo
- Corrigir: abrir `content/articles/AAAA/MM/<slug>.md` no GitHub → editar → *Commit*. O site atualiza-se em 1–2 minutos. Acrescentar no fim uma linha "**Correção (data):** …".
- Retirar: apagar o ficheiro e fazer *Commit*.

### 3.6 Reexecutar
*Actions* → escolher o workflow → **Run workflow**. O diário aceita o campo de peças para forçar `brent_fx` e/ou `gas_storage`. Um item já tratado não volta a ser redigido; para o repetir, apagar a sua linha em `data/state/processed.json`.

### 3.7 Consultar registos
- Cada execução: *Actions* → execução → passo "Recolher, redigir e validar".
- Histórico: `docs/ESTADO.md` (resumo), `data/runs/AAAA-MM.jsonl` (detalhe: fontes com erro, novos, publicados, revisão, rejeitados, pedidos de IA), `data/rejected/AAAA-MM.jsonl` (motivo de cada rejeição).

### 3.8 Alterar o aspeto do site
Modelos em `fluxo/site/templates/`, estilos em `fluxo/site/static/style.css`. Antes de enviar: `python -m pytest -q` e `python -m fluxo build --out _site --subdir news`, depois `python -m http.server -d _site` e abrir http://localhost:8000/news/ (as ligações internas usam o prefixo `/fluxoenergetico/news`, por isso a navegação completa só funciona publicada).

### 3.9 Recuperar o serviço
- **O diário deixou de correr:** o GitHub desativa agendamentos ao fim de 60 dias sem atividade no repositório. Em *Actions*, abrir o workflow e carregar em **Enable workflow**.
- **IA sem resposta (quota):** o sistema tenta o fornecedor seguinte e, sem nenhum, continua sem notícias. Ver o aviso no registo; volta a tentar no dia seguinte.
- **Site em baixo:** *Actions → Publicar site → Run workflow*. Se o GitHub Pages ficar indisponível ou o site passar a ter receitas, publicar no Cloudflare Pages (plano gratuito): ligar o repositório, comando de build `pip install -r requirements.txt && python -m fluxo build --out _site --subdir news`, pasta `_site`, e ajustar `base_url` ao novo endereço.
- **Fonte mudou de estrutura:** ver 3.1.
- **O pedido de revisão não abriu:** o GitHub recusa de vez em quando um envio sem dar motivo (aconteceu a 19/11/2026). Cada envio tenta 3 vezes. Se mesmo assim falhar, o diário guarda os rascunhos como artefacto da execução (14 dias: *Actions* → execução → *Artifacts*) e liberta a notícia do dia (`python -m fluxo release-review`), para que a tentativa extra seguinte a volte a escrever. Não é preciso fazer nada; o email das 8h30 indica a execução que falhou. Se já não houver tentativa extra nesse dia: *Actions → Diário → Run workflow* com a caixa *catch_up* marcada.

### 3.10 Cópias de segurança e exportação
Todo o projeto (código, fontes, dados, artigos, registos) está no repositório. Cópia completa: *Code → Download ZIP* ou `git clone`. Os artigos são Markdown com metadados e importam-se em qualquer outro sistema; os dados recolhidos são JSON Lines.

## 4. Limites gratuitos a vigiar
| Serviço | Limite | O que acontece se for excedido |
| --- | --- | --- |
| GitHub Actions (repositório público) | sem limite de minutos | — |
| GitHub Pages | site até 1 GB; ~100 GB/mês de tráfego (limite flexível); 10 builds/hora | aviso do GitHub; migrar para Cloudflare Pages |
| Gemini (quota gratuita) | limites por projeto não publicados nem garantidos (ver aistudio.google.com); modelos tentados por ordem: gemini-3.5-flash-lite → gemini-3.1-flash-lite → gemini-2.5-flash-lite (os 2.5 só para projetos que já os usavam) | modelo indisponível (404) → modelo seguinte; outra falha → fornecedor seguinte → sem notícia nesse dia; o motivo aparece no registo como «IA: …» |
| API do Instagram | 100 publicações por API em 24 h | irrelevante (2 por semana) |
| Token do Instagram | login unificado: não expira; login do Instagram: 60 dias | publicação falha até gerar novo token (1.5) |
| Cloudflare Workers AI (plano gratuito) | 10 000 «neurons» por dia (na prática, janela de 24 h: a 27/11 o erro 4006 continuou depois das 00:00 UTC); custo medido: FLUX.1 [schnell] ≈ 154 por imagem com 4 passos (305 com 8), FLUX.2 [klein] 4B ≈ 91; teto de 14 imagens por carrossel (≈ 2 150) + 3 por notícia. O workflow de teste só corre à mão, porque gasta a mesma quota | o pedido falha (sem cobrança no plano gratuito) e o diapositivo fica tipográfico; um erro 4xx para os pedidos seguintes desse carrossel |
