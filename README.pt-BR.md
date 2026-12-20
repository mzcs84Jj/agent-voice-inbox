# Agent Voice Inbox

O Agent Voice Inbox faz Claude Code e Codex produzirem um resumo curto, falado
localmente, ao terminar cada resposta final. Ele inclui uma caixa de entrada no
macOS para ouvir esses briefs quando for conveniente. É instalado uma vez no
Mac e ativado somente nos repositórios onde você quiser usar esse recurso.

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

## Requisitos

- macOS 14 ou superior para o app de inbox.
- Python 3.
- Xcode Command Line Tools para o app (`xcode-select --install`, se necessário).

## Instalação no macOS

```bash
git clone https://github.com/mzcs84Jj/agent-voice-inbox.git
cd agent-voice-inbox

# Instale o suporte ao Claude Code e Codex conforme precisar.
bash install-mac.sh
bash install-mac-codex.sh

# Compile, instale e abra o app de inbox na barra de menu.
bash install-mac-app.sh
```

Os instaladores preservam os hooks existentes e fazem backup antes de editar
configurações. O instalador do Codex não escreve em `AGENTS.md` global: as
instruções são sempre opt-in por projeto.

No Codex, aprove uma única vez os dois hooks no Codex CLI: execute `codex` e
depois `/hooks`. Esse comando não está disponível no chat do app ou da IDE.

Depois de atualizar o repositório, execute novamente os três comandos de
instalação.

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

Abra uma nova sessão do Claude Code ou Codex depois de ativar o projeto para
que as novas instruções sejam carregadas.

Também é possível fazer isso pelo app macOS: abra **Projects**, escolha
**Enable project**, selecione a pasta e depois Claude, Codex ou ambos, além do
idioma do brief. O app acrescenta somente o próprio bloco marcado ao
`CLAUDE.md` e/ou `AGENTS.md` selecionado.

Para verificar ou desativar:

```bash
python3 ~/.agent-voice-inbox/agent-voice-inbox.py status --agent claude
python3 ~/.agent-voice-inbox/agent-voice-inbox.py disable --agent claude
python3 ~/.agent-voice-inbox/agent-voice-inbox.py disable --agent codex
```

Também é possível remover o bloco marcado manualmente. Ele é propositalmente
curto para que cada equipe possa adaptar idioma, tamanho e redação.

## Idioma e voz

Use `--language pt-BR` ou `--language en` ao ativar um projeto para escolher o
idioma do brief. `VOICE_BRIEF_LOCALE` controla o idioma dos avisos do sistema.
`VOICE_BRIEF_RATE` controla a velocidade da fala no Codex (padrão: `190`).

## Voz natural do macOS

O app da Inbox chama `say` sem definir uma voz para usar a voz do sistema.
Escolha uma voz Siri natural em **System Settings → Accessibility →
Spoken Content → System Voice**. As vozes Siri funcionam pelo sistema, não por
uma seleção explícita com `-v`.

## Fluxo da inbox

Todo brief é registrado localmente. Projetos novos usam **Inbox** por padrão,
guardando sem tocar imediatamente. Em **Projects**, escolha **Speak** quando
quiser que um projeto reproduza o brief assim que ele chegar. O modo Speak é
controlado pelo app da barra de menu, que deve permanecer aberto para tocar
automaticamente.

O app separa briefs não ouvidos na **Inbox** e briefs já tocados no
**Histórico**. Use **Play** para ouvir e mover o item ao Histórico, **Show
more** para expandir um brief longo e **Discard** para apagá-lo. O histórico
guarda os últimos 30 dias e até 100 briefs por projeto. O indicador de não
ouvidos atualiza por uma notificação local do sistema de arquivos; ele não
consulta o banco em intervalos fixos.

O app macOS é o único responsável pela reprodução de Claude, Codex e Play
manual. Ele gera um arquivo temporário local com a voz do sistema macOS e usa o
player nativo para os controles de reprodução. O arquivo é apagado quando a fala
termina. Um brief só vai para o Histórico quando a própria reprodução for
concluída com sucesso.

Enquanto um áudio estiver tocando, o app mostra **Pause**, **Resume** e
**Stop**. Stop interrompe o áudio atual sem marcá-lo como ouvido; por isso, o
brief continua na Inbox. Ele não descarta os demais briefs.

Os flags de mute já existentes de Claude e Codex continuam sendo respeitados
pelo app. Um provider mutado não inicia reprodução automática ou manual até
ser desmutado pelo comando `--unmute` daquele provider.

## App de inbox (macOS)

O app roda na barra de menu e é instalado em
`~/Applications/AgentVoiceInbox.app`. O banco local fica em
`~/.agent-voice-inbox/inbox.sqlite3`; este projeto não envia texto de brief ou
áudio a serviços externos.

Use **Open window** no app da barra de menu para deixar uma janela de inbox
redimensionável em uma tela. O macOS lembra a última posição e tamanho; fechar
a janela mantém o app da barra de menu em execução.

Use **Projects** para adicionar um repositório já ativado e gerenciar a entrega
de cada projeto. Clique com o botão direito no ícone da barra de menu para
atalhos, incluindo **Open Inbox Window**, **Manage Projects** e **Send All
Projects to Inbox**.

**Send All Projects to Inbox** interrompe a reprodução imediata em todos os
projetos, mas continua deixando os briefs recebidos disponíveis na Inbox.

## Limitações

- macOS é o caminho mais testado. O runtime do Claude ainda contém alternativas
  locais menos testadas para Windows e Linux.
- O brief é tão preciso quanto o agente que o gera. Continue revisando diffs e
  testes antes de fazer commit.

## Licença

MIT.
