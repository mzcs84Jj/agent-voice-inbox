# Claude Code por voz

Pare de ler cada resposta longa do agente. Ouça só a parte que importa.

Este setup faz o Claude Code terminar cada resposta substantiva com um
resumo curto — **resultado, mudança principal, risco e o que ele precisa
de você** — e lê só esse resumo em voz alta, localmente, no seu Mac.

Combinado com ditado (segurar `fn` com o app do Muse para Mac, ou o
Ditado do macOS), o ciclo vira conversa: você fala o prompt, o Claude
trabalha, você ouve o resumo. Quando ele precisa da sua aprovação ou de
uma resposta, ele avisa em voz alta — e fica em silêncio no resto do tempo.

## Por quê

Agentes de código produzem muito texto: planos, logs, diffs, explicações
das explicações. Ler tudo isso o dia inteiro cansa — e a maior parte não
precisa dos seus olhos, precisa de uma decisão.

- **Áudio** para status, plano, risco e decisão.
- **Olhos** para o diff final, os testes e qualquer coisa sensível,
  antes do commit ou do PR.

## Como funciona

1. Um **output style** chamado `Voz` faz o Claude responder de forma
   concisa e terminar com um bloco `AUDIO_BRIEF` de no máximo 90
   palavras, escrito para ser ouvido.
2. Um **hook `Stop`** roda um script local quando o Claude termina,
   extrai só o resumo e fala com a voz do sistema do macOS. O resumo é o
   único gatilho da voz: sem resumo, sem voz. Rodadas de perguntas
   (Q1, Q2, Q3 ... de skills como /grill-me) terminam com
   `<!-- NO_AUDIO -->` e ficam em silêncio, para ler e responder por
   escrito. (`CLAUDE_VOICE_FALLBACK=1` restaura o comportamento antigo de
   falar as duas primeiras frases quando não há resumo.)
3. Um **hook `Notification`** fala quando o Claude precisa da sua
aprovação ou resposta. O lembrete de espera depois de ~60 segundos
("Ana, o Claude está esperando você") vem desligado; ligue com
`CLAUDE_VOICE_IDLE=1` se quiser.

Nada sai da sua máquina além do que o Claude Code já envia. A voz é a
local do macOS; o script não faz chamadas de rede e guarda só o último
resumo e uma flag de mudo em `~/.claude/voice-brief/`.

## Instalar (macOS)

```bash
git clone https://github.com/mzcs84Jj/agent-voice-inbox.git
cd agent-voice-inbox
bash install-mac.sh
```

O instalador copia o estilo e o hook para `~/.claude/`, junta os hooks
ao seu `settings.json` existente (com backup, sem apagar os seus) e
testa a voz. Depois, numa sessão nova do Claude Code:

```
/output-style Voz
```

### Escolha uma voz natural

O script chama `say` **sem** `-v`, de propósito: as vozes da Siri — as
que soam naturais — não podem ser escolhidas pelo `-v`; elas só falam
quando são a voz do sistema. Selecione uma em **System Settings →
Accessibility → Spoken Content → System Voice** e os resumos usam ela.

## Controles

```bash
python3 ~/.claude/hooks/speak-brief.py --repeat   # repete o último resumo
python3 ~/.claude/hooks/speak-brief.py --mute     # silencia (reunião)
python3 ~/.claude/hooks/speak-brief.py --unmute   # volta a falar
```

Configuração por variáveis de ambiente: `CLAUDE_VOICE_RATE`
(velocidade, padrão 190), `CLAUDE_VOICE_NAME` (forçar uma voz não-Siri),
`CLAUDE_VOICE_USER_NAME` (nome no lembrete; sem definir, usa o primeiro
nome da sua conta do macOS; vazio, nenhum nome), `CLAUDE_VOICE_IDLE=1`
(liga o lembrete de espera, desligado por padrão) e `CLAUDE_VOICE_FALLBACK=1` (fala as duas
primeiras frases quando não há resumo).

## Entrevista por voz: /grill-voice

O instalador também adiciona a skill `/grill-voice`. Ela te entrevista
sobre um plano, uma pergunta falada por vez: se você perguntar algo ou
disser "não entendi", ela fica na mesma pergunta; só avança com resposta
clara ou quando você disser "pode passar pra próxima". "Repete", "volta",
"pula" e "encerra e resume" também funcionam.

## Fale os prompts também

- **App do Muse para Mac**: segure `fn` e dite direto no terminal.
- **Ditado do macOS**: System Settings → Keyboard → Dictation, adicione
  Português (Brasil) e escolha um atalho.

Dica: dite em português mesmo, com os nomes técnicos em inglês. Confira
nomes, números e caminhos antes do Enter.

## Codex (macOS)

O repositório também inclui uma integração para Codex: o hook `Stop` lê o
`AUDIO_BRIEF` da resposta final e o fala com a voz do sistema; o hook
`PermissionRequest` avisa quando o Codex pede aprovação.

```bash
bash install-mac-codex.sh
```

O instalador preserva seus hooks e instruções globais existentes em
`~/.codex/`, criando backup antes de editar. Ele adiciona a instrução de brief
ao `AGENTS.md` global, portanto vale para sessões novas do Codex. Para confiar
os hooks, abra o Terminal, rode `codex` e então use `/hooks` no **Codex CLI**.
Esse comando não existe no chat do app/IDE. Revise e confie nos hooks locais
uma única vez antes de usá-los nos demais clientes.

Versões antigas deste projeto usavam o nome genérico
`~/.codex/hooks/speak-brief.py`. Para evitar sobrescrever ou ativar dois hooks,
o instalador preserva essa configuração e para com uma mensagem. Se você tiver
certeza de que o hook antigo é desta integração, migre explicitamente com:

```bash
bash install-mac-codex.sh --migrate-legacy
```

O script antigo é mantido em disco e a configuração é salva em backup.

O Codex não oferece o mesmo lembrete de inatividade do Claude Code. Os controles
de voz são os mesmos, agora sob `~/.codex/hooks/agent-voice-inbox-speak-brief.py`.

```bash
python3 ~/.codex/hooks/agent-voice-inbox-speak-brief.py --status  # estado atual e último brief
python3 ~/.codex/hooks/agent-voice-inbox-speak-brief.py --mute    # silencia
python3 ~/.codex/hooks/agent-voice-inbox-speak-brief.py --unmute  # reativa
python3 ~/.codex/hooks/agent-voice-inbox-speak-brief.py --repeat  # repete o último brief
```

Use `VOICE_BRIEF_RATE` para ajustar a velocidade (padrão: `190`). O brief
falado contém apenas resultado, mudança principal e risco ou atenção.

Para remover a integração do Codex sem apagar outros hooks ou instruções:

```bash
bash uninstall-mac-codex.sh
```

## Limitações

- O caminho polido hoje é macOS. O script tem ramos para Windows
  (System.Speech) e Linux (Piper/espeak-ng/spd-say), menos testados —
  contribuições são bem-vindas.
- O resumo é tão honesto quanto o modelo que o escreve. Continue
  revisando diff e testes com os olhos antes de commitar.

## Licença

MIT.
