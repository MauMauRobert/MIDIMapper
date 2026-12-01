# MIDIMapper

Transforma qualquer controlador MIDI USB (ex.: SMC-PAD Pocket) em um painel de atalhos para o Windows. Gratuito, sem limite de macros.

## Como usar

1. Execute `dist\MIDIMapper.exe` (não precisa instalar).
2. Pressione um pad, botão ou knob do controlador. Aparece um bloco **Atribuir**.
3. Clique no bloco, clique em **Adicionar passo**, configure e clique em **Salvar**.

Cada macro pode ter vários passos, executados em ordem. Arraste pela alça ⋮⋮ para reordenar.

## Ações disponíveis

| Ação | O que faz |
|---|---|
| Atalho de teclado | Grava qualquer combinação (Ctrl+Shift+S, Alt+Tab, F13–F24…). Sequências separadas por vírgula. |
| Abrir programa | Abre um .exe com argumentos opcionais, ou traz a janela para frente se já estiver aberto. |
| Abrir pasta / site / arquivo | Abre no Explorer, no navegador ou no programa padrão. |
| Executar comando | Roda no CMD ou PowerShell, com ou sem janela. |
| Digitar texto | Digita qualquer texto, com acentos e emojis. |
| Controle de mídia | Play/Pause, próxima, anterior, teclas do navegador… |
| Volume do sistema | Aumenta, diminui, define, muta, ou segue um knob/fader. |
| Mouse | Cliques, rolagem, mover o cursor. |
| Tocar som / Parar sons | WAV/MP3, tocar a cada toque ou iniciar/parar. |
| Aguardar | Pausa entre passos (ms). |
| OBS Studio | Cena, gravar, transmitir, pausar, câmera virtual, replay, mostrar/ocultar fonte, mutar, volume (com knob), atalhos do OBS. |
| Trocar perfil | Próximo, anterior ou um perfil específico. |
| Enviar MIDI | Envia nota/CC/PC para o controlador (acender LEDs). |

## Modos de disparo

- **Ao pressionar** / **Ao soltar**
- **Segurar**: atalhos ficam pressionados enquanto você segura o pad (push-to-talk).
- **A cada mudança de valor** (knobs/faders): por exemplo, volume do Windows ou volume de uma fonte do OBS.
- **Girar**: uma lista de passos para cada direção do knob (absoluto ou relativo/encoder).
- Filtro opcional por canal MIDI e limite configurável para botões que enviam CC.

## Perfis

- Crie quantos quiser no botão de perfil no topo.
- **Ativar automaticamente para aplicativos**: o perfil muda sozinho quando o programa escolhido fica em foco, e pode voltar ao anterior depois.
- Também é possível trocar de perfil pelo ícone na bandeja.

## Cores dos pads (M-VAVE SMC-PAD / SMC-PAD Pocket)

No cartão do dispositivo, clique em **Cores dos pads** (ou **Arquivo → Cores dos pads**):

- Escolha o preset (1–4) e o Pad Bank (1–7), clique num pad e escolha a cor e o brilho. O LED muda na hora.
- Cada perfil pode ter um Pad Bank (Editar perfil → SMC-PAD: Pad Bank deste perfil). Ao trocar de perfil, o aparelho troca de banco e de cores junto.
- O Pad Bank ativo de cada preset aparece com ●.
- No editor de macro, **Cor do pad no SMC-PAD** pinta o pad daquela macro. Ao escolher um app em "Abrir programa", a cor principal do ícone é usada automaticamente (ex.: WhatsApp → verde). Você pode trocar a cor ou clicar em **Puxar do ícone** de novo. A cor é gravada no aparelho ao salvar a macro. Use **Ativar Pad Bank X no aparelho** para trocar de banco sem o MidiSuite.
- Pressione um pad no controlador para encontrá-lo na tela.
- **Aplicar ao banco inteiro** pinta os 16 pads de uma vez. Preto apaga o LED.
- **Salvar no aparelho** grava na memória do SMC-PAD, para que as cores continuem depois de desligar.
- Feche o MidiSuite antes, porque os dois usam a mesma porta USB.

Isso usa o protocolo SysEx do MidiSuite, descoberto por engenharia reversa (github.com/spectalive/smc-pad) e conferido no SMC-PAD Pocket (firmware `SMC-PAD Pocket_004`).

## Outros recursos

- Detecta controladores conectados e desconectados na hora; cada dispositivo pode ser ativado/desativado e ganhar um apelido.
- Gerenciar macros: editar, duplicar (pressione o controle de destino), excluir, importar (mesclar/substituir) e exportar.
- Iniciar com o Windows, minimizar para a bandeja, iniciar minimizado.
- Os dados ficam em `%APPDATA%\MIDIMapper\macros.json`, salvos automaticamente.

## OBS

No OBS: **Ferramentas → Configurações do servidor WebSocket → Ativar servidor**. No MIDIMapper: **⚙ → OBS Studio**, ative e informe a porta (padrão 4455) e a senha.

## Desenvolvimento

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python run.pyw --debug
```

Gerar o executável: `powershell -ExecutionPolicy Bypass -File build.ps1`. O resultado fica em `dist\MIDIMapper.exe`.

Dica: se o controlador aparecer como “Em uso por outro programa”, feche DAWs ou outros apps MIDI. No Windows, uma porta MIDI só pode ser aberta por um programa de cada vez.
