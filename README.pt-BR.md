# Agent Voice Inbox

O Agent Voice Inbox faz Claude Code e Codex produzirem um resumo curto, falado
localmente, ao terminar cada resposta final. Ele é instalado uma vez no Mac e
ativado somente nos repositórios onde você quiser usar esse recurso.

A LLM escreve um bloco visível `[[AUDIO_BRIEF]]`; um hook local extrai esse
bloco e usa a voz do sistema do macOS. O projeto não envia seu texto nem seu
áudio para um serviço externo.

[Read in English](README.md)

## Arquitetura

- **Instalação na máquina** instala apenas runtime, hooks e controles locais de
  voz. Ela não altera instruções de nenhum projeto.
- **Ativação por projeto** acrescenta um bloco marcado ao `CLAUDE.md` do Claude
  Code ou ao `AGENTS.md` do Codex, preservando as instruções já existentes.
- **Desativação por projeto** remove somente esse bloco marcado; nunca remove
  instruções próprias do repositório.

Assim, uma sessão nova já sabe gerar o brief nos projetos ativados. Não há
output style nem comando recorrente para lembrar.

## Instalação no macOS

```bash
git clone https://github.com/mzcs84Jj/agent-voice-inbox.git
cd agent-voice-inbox

# Instale uma integração ou as duas.
bash install-mac.sh
bash install-mac-codex.sh
```

Os instaladores preservam os hooks existentes e fazem backup antes de editar
configurações. O instalador do Codex não escreve em `AGENTS.md` global: as
instruções são sempre opt-in por projeto.

No Codex, aprove uma única vez os dois hooks no Codex CLI: execute `codex` e
depois `/hooks`. Esse comando não está disponível no chat do app ou da IDE.

## Ativar em um projeto

Execute o comando adequado na raiz do repositório.

```bash
# Claude Code; português do Brasil é o padrão.
python3 ~/.agent-voice-inbox/agent-voice-inbox.py enable --agent claude

# Codex, em inglês.
python3 ~/.agent-voice-inbox/agent-voice-inbox.py enable --agent codex --language en

# Ative os dois agentes no mesmo projeto.
python3 ~/.agent-voice-inbox/agent-voice-inbox.py enable --agent all
```

O comando pode ser repetido: ele atualiza somente o bloco que pertence ao Agent
Voice Inbox. Ele não faz commit nem adiciona arquivos ao Git. Revise o arquivo
do projeto e faça commit apenas se isso fizer sentido naquele repositório.

Para verificar ou desativar:

```bash
python3 ~/.agent-voice-inbox/agent-voice-inbox.py status --agent claude
python3 ~/.agent-voice-inbox/agent-voice-inbox.py disable --agent claude
python3 ~/.agent-voice-inbox/agent-voice-inbox.py disable --agent codex
```

Também é possível remover o bloco marcado manualmente. Ele é propositalmente
curto para que cada equipe possa adaptar idioma, tamanho e redação.

## Controles de voz

Claude Code:

```bash
python3 ~/.claude/hooks/agent-voice-inbox-claude-speak-brief.py --mute
python3 ~/.claude/hooks/agent-voice-inbox-claude-speak-brief.py --unmute
python3 ~/.claude/hooks/agent-voice-inbox-claude-speak-brief.py --repeat
```

Codex:

```bash
python3 ~/.codex/hooks/agent-voice-inbox-speak-brief.py --mute
python3 ~/.codex/hooks/agent-voice-inbox-speak-brief.py --unmute
python3 ~/.codex/hooks/agent-voice-inbox-speak-brief.py --repeat
```

Use `VOICE_BRIEF_LOCALE=pt-BR` ou `VOICE_BRIEF_LOCALE=en` para as mensagens do
sistema. `VOICE_BRIEF_RATE` controla a velocidade no Codex (padrão `190`). O
Claude também aceita as variáveis anteriores `CLAUDE_VOICE_*` para voz,
velocidade, notificações de espera e fallback.

## Voz natural do macOS

Por padrão, os hooks chamam `say` sem definir uma voz para usar a voz do
sistema. Escolha uma voz Siri natural em **System Settings → Accessibility →
Spoken Content → System Voice**. As vozes Siri funcionam pelo sistema, não por
uma seleção explícita com `-v`.

## Escopo atual

Hoje o runtime fala o brief imediatamente. Um futuro app local de menu pode
reaproveitar essa ativação por projeto para oferecer inbox, mute por projeto,
fila de reprodução, notificações e descarte.

## Limitações

- macOS é o caminho mais testado. O runtime do Claude ainda contém alternativas
  locais menos testadas para Windows e Linux.
- O brief é tão preciso quanto o agente que o gera. Continue revisando diffs e
  testes antes de fazer commit.

## Licença

MIT.
