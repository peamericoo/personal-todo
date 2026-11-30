# Cliente desktop

Consulte o [README principal](../README.md) para os requisitos, a instalação por plataforma e a configuração MCP.

O Linux/Kubuntu é o caminho validado. O cliente usa GTK 3, Python e consultas MCP resumidas; a lista é carregada em páginas e mantida em memória durante a sessão. A pesquisa e a navegação usam esse cache, atualizado em tempo real pelo fluxo `/events` do servidor. Com uma bandeja StatusNotifierItem disponível, fechar a janela a oculta e clicar no ícone a reabre. O botão **Sair** encerra o processo. Sem bandeja, fechar encerra normalmente.

## Uso

- Alterne lista e grade no cabeçalho; selecione uma pasta na árvore.
- Clique no título de uma tarefa para editar prazo, tags, lembrete e descrição. A descrição é Markdown, com prévia e atalhos; não é um editor completo de blocos. Use Tab para focar uma tarefa e Espaço para abrir a prévia ampliada. A renderização CommonMark usa python3-markdown-it, com visualização básica de reserva se indisponível.
- Clique com o botão direito em uma lista ou use o lápis para personalizá-la. Nome é sincronizado no servidor; emoji ou ícone é local. Use Excluir para remover a lista ou o grupo e todos os seus descendentes após confirmação.
- Histórico mostra as tarefas atualmente concluídas e a última atualização, não um registro imutável de eventos.
- O som original de conclusão usa `paplay` ou `pw-play` no Linux; `TODO_SOUND=0` o desativa.

As divisórias laterais podem ser arrastadas e suas larguras ficam salvas localmente. Os calendários GTK selecionam prazos e lembretes. O editor aceita até três tags por atividade; clique com o botão direito em uma tag para escolher sua cor; essa escolha fica salva neste computador e não é sincronizada nem escolhida pela IA.

## Kanban e Projetos

- **Kanban** (menu lateral): quadro pessoal. Arraste cartões entre colunas e dentro delas; arraste o cabeçalho de uma coluna para reordená-la. Clique em um cartão para o painel de detalhes (prioridade e quadro incluídos); duplo clique abre a prévia; botão direito abre ações (mover, prioridade, concluir, subtarefa, tirar do quadro, excluir).
- Menu “…” da coluna: renomear, cor, limite WIP (o contador fica vermelho ao exceder), coluna de conclusão, mover, nova coluna e excluir (escolhendo o destino dos cartões).
- **Quadros**: todos os quadros (Kanban pessoal + projetos) empilhados numa só página, sem paginação. Clique no cabeçalho para recolher/expandir (lembrado entre sessões); arraste cartões de um projeto para outro; “tela cheia” abre o quadro sozinho.
- **Projetos**: grade com status, progresso e atrasos; clique para abrir o quadro do projeto; botão direito para status, edição e exclusão.
- Na lista de tarefas, o ícone de colunas envia a tarefa ao Kanban pessoal.
- O indicador **Ao vivo** na barra lateral mostra a conexão em tempo real; mudanças feitas pela IA aparecem sem atualizar.

## Lista de tarefas

- Hierarquia: subtarefas ficam recuadas com linha-guia; o pai mostra o progresso (barra + `2/5`). A trilha da pasta aparece em cinza quando a lista mistura pastas.
- Ordenação no cabeçalho: **Ordem manual**, Prazo, Prioridade, Nome ou Mais recentes (concluídas sempre por último). A escolha fica salva.
- Na ordem manual, arraste pela alça ⋮⋮: soltar na parte de cima/baixo de uma tarefa posiciona antes/depois; soltar no meio a torna subtarefa.
- Teclado (tarefa focada): Alt+↑/↓ move, Alt+→ vira subtarefa da anterior, Alt+← sobe um nível, Enter abre detalhes, Espaço abre a prévia, Delete exclui.
- Botão direito: detalhes, prévia, subtarefa, mover, nível, prioridade, quadro e exclusão.

## Datas e descrições

- Prazo e lembrete abrem um calendário com atalhos (Hoje, Amanhã, Sexta, Próx. semana, +1 mês / Em 1 hora, Hoje 18:00, Amanhã 09:00…), dias com prazos marcados, horário com 09:00/13:00/18:00 e duplo clique para aplicar.
- A prévia Markdown respeita níveis de título (H1 > H2 > H3), listas aninhadas, checklists, citações, código, tabelas, riscado e régua.

## Sons

`complete.wav` (tarefa concluída), `drop.wav` (cartão/tarefa solto) e `milestone.wav` (último cartão de um projeto concluído) são marimbas sintetizadas por `tools/make_sounds.py`. `TODO_SOUND=0` desativa.

## Lembretes

No Linux, o instalador cria uma entrada de início automático da sessão gráfica para `reminders-linux.sh`. O processo usa o endereço e a chave fornecidos por variáveis de ambiente ou pelo arquivo `~/.config/personal-todo/connection.json` descrito no README principal. Ele consulta o servidor a cada 60 segundos e registra os lembretes entregues localmente para evitar repetição. A máquina e a sessão devem estar ativas; se o horário passar enquanto estiver desligada, o aviso é tentado na próxima sincronização.

O caminho macOS usa `osascript` e ainda precisa de teste e empacotamento. Windows ainda não possui entrega habilitada: aplicações desktop precisam de registro e AppUserModelID adequados. Nenhuma garantia de funcionamento de lembretes ou bandeja fora do Linux/Kubuntu é feita nesta versão.
