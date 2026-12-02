# Soia

<div align="center">

![Python](https://img.shields.io/badge/Python-3.10+-blue?style=for-the-badge&logo=python)
![Status](https://img.shields.io/badge/Status-Alpha-orange?style=for-the-badge)
![Platform](https://img.shields.io/badge/Platform-Linux-lightgrey?style=for-the-badge)
![AI](https://img.shields.io/badge/AI-Ollama%20Local-success?style=for-the-badge)

### Assistente pessoal local com automação e acesso controlado ao computador

</div>

---

## Visão geral

A Soia é uma CLI em Python que combina IA local pelo Ollama com ferramentas de arquivos, terminal, sistema e aplicativos. A IA não executa código livremente: ela pode apenas solicitar ações registradas, cujos argumentos e permissões são validados fora do modelo.

O acesso ao PC é **negado por padrão**. Antes do primeiro uso local, a Soia pergunta quais recursos podem ser utilizados. Recusar o acesso não impede a conversa com a IA.

## Principais recursos

- Chat interativo ou pontual com Ollama local.
- Consentimento separado por categoria e revogação completa.
- Pastas autorizadas, com bloqueio de caminhos externos e links simbólicos de escape.
- Listagem, busca por nome e conteúdo, leitura e escrita de arquivos.
- Criação de pastas, movimentação e organização por tipo de arquivo.
- Simulação (`--dry-run`), prévia de alterações e diff antes de sobrescrever.
- Desfazimento de criações e movimentações compatíveis.
- Terminal sem `shell=True`, com confirmação, timeout e saída limitada.
- Métricas de CPU, memória, discos, rede e processos.
- Abertura confirmada de URLs, arquivos e aplicativos.
- Histórico local de decisões com redação de dados sensíveis.
- Comandos Git e geradores de projetos frontend.
- Testes automatizados para segurança e comportamento da CLI.

## Requisitos

- Linux.
- Python 3.10 ou superior.
- Git.
- Ollama apenas para os recursos de IA.

## Instalação

### Instalador local sem root

No Ubuntu/Debian, instale os requisitos caso necessário:

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip git
```

A instalação da Soia em si não usa `sudo`. Entre no diretório do projeto e execute:

```bash
cd Soia-Alpha
./install.sh
```

O instalador POSIX prepara `.venv`, instala as dependências, copia o launcher para `~/.local/bin/soia` e registra a localização do projeto em `~/.local/share/soia/project-path`.

Se `~/.local/bin` ainda não estiver no PATH, ative-o no terminal atual:

```bash
export PATH="$HOME/.local/bin:$PATH"
```

Para Bash, torne a configuração permanente:

```bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
source ~/.bashrc
```

Para Zsh, use `~/.zshrc` em vez de `~/.bashrc`. O instalador também apresenta essas instruções quando necessário e não modifica arquivos de shell automaticamente.

Teste e configure:

```bash
soia --version
soia --help
soia permissions --setup
```

O launcher encaminha todos os argumentos à aplicação sem reconstruí-los. Somente `--version` ou `-V`, quando usado isoladamente, é respondido diretamente pelo launcher. Se o diretório do projeto for movido, execute `./install.sh` novamente a partir do novo local.

### Execução manual sem instalar o launcher

```bash
cd Soia-Alpha
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py --help
```

## Configurar a IA local

Instale o Ollama seguindo a [documentação oficial](https://ollama.com/download). A Soia não executa scripts remotos de instalação automaticamente.

```bash
ollama serve
ollama pull llama3.1:8b
```

Em outro terminal:

```bash
soia chat
```

Configurações opcionais:

```bash
export SOIA_MODEL="llama3.1:8b"
export SOIA_OLLAMA_HOST="http://127.0.0.1:11434"
```

`SOIA_OLLAMA_HOST` aceita somente `127.0.0.1`, `localhost` ou `::1`. Servidores remotos são recusados para evitar o envio acidental de conversas e conteúdos locais.

## Consentimento e privacidade

Na primeira execução interativa, ou antes da primeira ação local, a Soia pergunta separadamente sobre:

| Permissão | Finalidade |
|---|---|
| `system.read` | Consultar métricas e processos do sistema |
| `files.read` | Listar, pesquisar e ler arquivos |
| `files.write` | Criar, editar, mover e organizar arquivos |
| `process.execute` | Executar comandos no terminal |
| `apps.open` | Abrir URLs, arquivos e aplicativos |

Todas começam desativadas. A pasta atual só é autorizada se o usuário confirmar. Outras pastas podem ser adicionadas depois:

```bash
soia permissions --allow-root /caminho/da/pasta
soia permissions --remove-root /caminho/da/pasta
```

Revisar ou reconfigurar:

```bash
soia permissions
soia permissions --setup
```

Revogar todos os acessos e pastas:

```bash
soia permissions --revoke
```

### Proteções padrão

- A raiz do sistema não pode ser autorizada como pasta de trabalho.
- Diretórios como `/etc`, `/proc`, `/sys`, `/dev` e `/usr` são protegidos.
- `.env`, chaves privadas, arquivos de credenciais e pastas como `.ssh` e `.gnupg` são bloqueados.
- As próprias permissões, o histórico e o journal da Soia não podem ser alterados pelas ferramentas de arquivos.
- Buscas não seguem links simbólicos para fora da pasta autorizada.
- A IA não pode chamar `exec`, executar scripts memorizados ou criar novas ferramentas em tempo de execução.

### Onde os dados ficam

Por padrão:

```text
~/.config/soia/permissions.json
~/.local/state/soia/audit.jsonl
~/.local/state/soia/operations.json
```

As variáveis `SOIA_CONFIG_HOME` e `SOIA_STATE_HOME` permitem alterar essas localizações.

O histórico registra horário, ação, permissão, resultado e caminhos necessários para auditoria. Conteúdos de arquivos, tokens e senhas são redigidos. Para comandos, são guardados apenas o executável e a quantidade de argumentos; para URLs, somente esquema e host.

## Uso

### Chat com IA

Conversa interativa:

```bash
soia chat
```

Mensagem pontual:

```bash
soia chat "Quais arquivos Python existem nesta pasta?"
```

Simular ações sem aplicar alterações:

```bash
soia chat --dry-run "Organize esta pasta por tipo de arquivo"
```

No modo interativo, use `/limpar` para apagar o histórico em memória e `/sair` para encerrar.

### Arquivos

```bash
soia files list /caminho/autorizado
soia files list . --json
soia files search "relatorio" --path .
soia files search-content "TODO" --path .
soia files read ./notas.txt
```

Criar ou alterar:

```bash
soia files write ./nota.txt --content "Minha anotação"
soia files write ./nota.txt --content "Novo texto" --overwrite
soia files mkdir ./documentos
soia files move ./nota.txt ./documentos/nota.txt
```

Organizar e simular:

```bash
soia files organize . --dry-run
soia files organize .
soia files undo --dry-run
soia files undo
```

Sobrescrita exige `--overwrite` e confirmação. O `undo` não remove um arquivo criado pela Soia se seu conteúdo tiver sido modificado posteriormente. Substituições de conteúdo não são desfeitas automaticamente.

### Terminal

Use `--` para separar as opções da Soia do comando:

```bash
soia run --cwd /caminho/autorizado -- git status --short
soia run --dry-run -- python3 --version
```

A execução usa argumentos separados e `shell=False`, sem operadores de shell, `sudo` ou entrada interativa oculta. Comandos propostos pela IA possuem uma lista restrita e operações Git limitadas à leitura.

**Importante:** um comando digitado diretamente pelo usuário ainda executa com as permissões da conta do sistema operacional e **não é um sandbox**. A prévia e a confirmação não tornam um comando desconhecido seguro. Revise sempre o executável, os argumentos e o diretório.

### Sistema

```bash
soia system
soia system --processes --limit 10
soia infosystem
soia system --json
```

`infosystem` abre o painel ao vivo; pressione Enter para sair. A listagem de processos não coleta linhas de comando ou seus argumentos.

### Aplicativos e links

```bash
soia open "https://github.com/ArthurEnzol/Soia-Alpha"
soia open ./documento.txt
soia launch firefox
```

Essas ações exigem `apps.open` e confirmação. Arquivos também precisam de `files.read` e devem estar em uma pasta autorizada.

### Histórico

```bash
soia history
soia history --limit 50
soia history --json
```

### Git e projetos

Os comandos antigos continuam disponíveis e agora passam pela política do terminal:

```bash
soia git --status
soia git --add .
soia git --commit "feat: descrever alteração"
soia git --push --branch main
```

Criar estruturas frontend:

```bash
soia create --type frontend --tech react --path ./meu-app
soia create --type frontend --tech typescript --path ./meu-app-ts
soia create --type frontend --tech nextjs --path ./meu-app-next
```

O Project Builder interrompe a operação se encontrar arquivos que seriam substituídos.

## Ajuda e saída JSON

Todos os comandos aceitam `--help` ou `--ajuda` sem iniciar o consentimento:

```bash
soia --help
soia files --help
soia files search-content --help
```

Consultas frequentes também oferecem `--json`, incluindo listagem, buscas, leitura, sistema, terminal e histórico.

## Desenvolvimento e testes

```bash
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

A suíte cobre, entre outros casos:

- Consentimento negado e revogação.
- Bloqueio de arquivos protegidos e escape por symlink.
- Confirmação e simulação de operações.
- Prevenção de injeção de shell.
- Argumentos Git destrutivos propostos pela IA.
- Respostas malformadas ou código gerado pelo modelo sem execução.
- Redação do histórico de auditoria.
- Proteção contra sobrescrita nos geradores de projetos.

## Estrutura principal

```text
Soia-Alpha/
├── main.py                 # CLI Typer
├── src/
│   ├── actions/            # Arquivos, terminal, sistema, apps e registro
│   ├── core/               # Integração estruturada com Ollama
│   ├── security/           # Consentimento, política e auditoria
│   ├── ui/                 # Chat, menus, prévias e confirmações
│   └── utils/              # Configuração e geradores de projetos
├── tests/
├── requirements.txt
└── requirements-dev.txt
```

## Limites atuais

- O foco desta versão é Linux e terminal.
- Não há controle remoto, acesso oculto ou elevação de privilégios.
- A qualidade das respostas depende do modelo local e de sua capacidade de produzir JSON válido.
- Permissões e confirmações reduzem riscos, mas não substituem backups, contas com privilégios mínimos ou sandbox do sistema operacional.

## Convenção de commits

O projeto utiliza Conventional Commits com mensagens informativas, por exemplo:

```text
feat(files): adicionar busca textual em arquivos autorizados
fix(security): impedir contorno de escopo por comandos da IA
docs(readme): documentar permissões e novos comandos
```

## Licença

MIT.
