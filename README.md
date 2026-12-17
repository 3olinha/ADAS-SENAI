<p align="center">
  <img src="assets/adas_icon.png" alt="Ícone ADAS" width="110" />
</p>

<h1 align="center">ADAS – Acompanhamento de Alunos do SENAI</h1>

<p align="center">
  <b>Organize turmas, Unidades Curriculares, avaliações contínuas, Soft Skills, alunos evadidos e relatórios em PDF em poucos cliques — sem fórmulas quebradas no Excel e sem instalar nada!</b>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-004A8F?style=for-the-badge&logo=windows" alt="Windows 10/11" />
  <img src="https://img.shields.io/badge/Portátil-PC%20ou%20Pendrive-15803D?style=for-the-badge" alt="Portátil" />
  <img src="https://img.shields.io/badge/Tema-Claro%20%26%20Escuro-F25C05?style=for-the-badge" alt="Claro e Escuro" />
  <img src="https://img.shields.io/badge/Versão%20Oficial-v1.2.2-16A34A?style=for-the-badge" alt="Versão v1.2.2" />
</p>

> **Versão Oficial Atual (`v1.2.2`)**: Agora com os **8 critérios oficiais de Soft Skills Criteriosa**, **Média Ponderada normalizada (`20% Soft + 80% Hard`)**, **notas arredondadas sem casas decimais** e botões **`↩ Desfazer` (`Ctrl+Z`) / `↪ Avançar` (`Ctrl+Y`)**! Quem já utiliza versões anteriores receberá automaticamente o aviso verde **`✨ Nova Versão Disponível`** no topo do programa para atualizar com 1 clique mantendo todas as turmas e notas salvas.

---

## Por que usar o ADAS?

O **ADAS** nasceu na rotina real de sala de aula para substituir planilhas trabalhosas e sujeitas a erros por um programa **limpo, rápido, portátil e intuitivo** feito sob medida para o dia a dia do docente:

- **Zero instalação**: basta baixar o `ADAS.exe` e dar dois cliques em qualquer computador com **Windows 10 ou 11**.
- **100% Portátil (Modo Híbrido Inteligente)**:
  - No **computador pessoal**: salva seus dados com segurança no Windows, mantendo sua pasta limpa apenas com o `ADAS.exe`.
  - No **pendrive**: detecta automaticamente o pendrive, grava os dados dentro dele e **não deixa nenhum rastro** no computador da sala de aula!
- **Compartilhamento seguro**: ao enviar o arquivo `ADAS.exe` para outro professor, o programa abre **totalmente em branco** (nenhum dado pessoal ou de turma viaja dentro do executável).
- **100% offline no uso diário**: funciona normalmente sem internet; quando há conexão, faz apenas uma verificação rápida e silenciosa ao abrir para avisar se existe versão nova.

---

## Como baixar e começar em 1 minuto

1. Acesse a aba **[Releases (Última Versão)](https://github.com/3olinha/ADAS-SENAI/releases/latest)**.
2. Baixe o arquivo **`ADAS-v1.2.2-Windows.zip`**.
3. Extraia o arquivo **`ADAS.exe`** para a pasta que preferir (Área de Trabalho ou Pendrive).
4. Dê dois cliques em **`ADAS.exe`** e pronto!

> **Aviso de Antivírus (Windows SmartScreen / Avast / AVG):**
> Como o ADAS é um projeto docente gratuito e de código aberto sem certificado digital pago, na primeira execução alguns antivírus podem exibir um aviso preventivo por ser um arquivo recém-compilado:
> - **Windows Defender / SmartScreen** (*"O Windows protegeu o computador"*): clique em **Mais informações → Executar assim mesmo**.
> - **Avast / AVG** (*"É preciso analisar isso com mais cuidado"* — CyberCapture): clique em **`Mais opções ▾`** → **`Abrir normalmente`** (ou adicione a pasta do `ADAS.exe` em *Menu ☰ → Configurações → Geral → Exceções*).
>
> Todo o código-fonte está aberto neste repositório e cada versão publicada acompanha o código de integridade **SHA-256** para total transparência.

---

## Principais Recursos

### 1. Importação Automática em PDF ou Excel (`.xls`) + Destaque Visual
- **Importe direto do Portal do Docente**: vá na turma desejada no Portal do Docente, clique na guia **Alunos** e baixe a lista em **PDF (preferencialmente)** ou **`.xls`** e anexe no ADAS.
- **Preenchimento automático inteligente (PDF)**: o programa lê automaticamente o **Código do Evento**, o **Tipo de Curso**, o **Nome do Curso**, o **Turno** e todos os **estudantes** (inclusive em listas com várias páginas).
- **Sinalização por cores**: assim que você anexa o arquivo, os campos preenchidos automaticamente ficam em **verde bem clarinho** e o que falta preencher manualmente (como a **Empresa**) fica em **vermelho clarinho** — impossível esquecer algum campo!
- **Cadastro Manual de Alunos**: o diário ainda não saiu? Digite os nomes ou use **Colar lista** (vários nomes de uma só vez). Quando o arquivo oficial ficar pronto depois, basta importar em *Editar Turma* — todas as notas já lançadas são preservadas automaticamente.

<p align="center">
  <img src="docs/screenshots/02_importacao_pdf.png" alt="Criação de Turma com Importação de PDF e Destaque Verde/Vermelho" width="90%" />
</p>

<p align="center">
  <img src="docs/screenshots/01_tela_inicial.png" alt="Tela Inicial - Minhas Turmas" width="90%" />
</p>

---

### 2. Unidades Curriculares (Matérias) e Gestão de Alunos Evadidos
- Cada turma agrupa quantas **Unidades Curriculares** você ministrar ao longo do curso, mantendo os mesmos estudantes e avaliações independentes por matéria.
- **Aluno Evadido vs. Exclusão Definitiva**:
  - **Marcar como Evadido**: o aluno sai imediatamente da tela de lançamento de notas e não infla a contagem de reprovados, mas **suas notas anteriores ficam preservadas** (você pode restaurá-lo a qualquer momento em *Gerenciar Alunos*) e ele aparece automaticamente no final dos relatórios PDF destacado em **vermelho** com **`EVADIDO`** na coluna Situação.
  - **Excluir definitivamente**: remove o estudante de todas as telas e relatórios.

<p align="center">
  <img src="docs/screenshots/03_unidades_curriculares.png" alt="Unidades Curriculares da Turma" width="90%" />
</p>

---

### 3. Lista de Notas Inteligente (Claro e Escuro)
- **Coluna `Nome do Aluno` sempre fixa na tela**: mesmo com muitas aulas contínuas abertas e rolando a tabela horizontalmente para a direita, o número e o **Nome do Aluno** permanecem congelados à esquerda (como no Excel) para lançar notas sem nunca perder a linha!
- **Dois modos de cálculo da nota por Unidade Curricular (à escolha do professor)**:
  - **Soma Direta (`100 pts` — padrão)**: `Soft Skills (20 pts)` fixa + avaliações personalizadas somando até `80 pts` = `100 pts`.
  - **Média Ponderada (`20% + 80%` — opcional)**: ideal quando as avaliações técnicas (*Hard Skills*) ultrapassam 80 pontos (ex.: `100`, `110`, `120`, `150` pts) ou quando o professor distribui uma escala diferente em *Soft Skills* (padrão sugerido `20`, mas editável!). Todas as notas e o resultado final (0 a 100) são **arredondados automaticamente sem casas decimais** (`,5` para cima):
    > **`Nota Final = ((Pontos Soft ÷ Total Máximo Soft) × 20) + ((Pontos Hard ÷ Total Máximo Hard) × 80)`**
- **Desfazer (`↩` / `Ctrl+Z`) e Avançar (`↪` / `Ctrl+Y`) + Aviso Preventivo**:
  - Memoriza até os últimos **30 passos** na tela de notas — se você editar um valor de avaliação por engano, apagar algo ou digitar uma nota errada, basta clicar em **`↩ Desfazer`** (ou **`↪ Avançar`** se desfizer demais) para restaurar todas as notas instantaneamente!
  - Antes de reduzir o valor máximo de uma avaliação que já possui notas maiores lançadas, o programa exibe um aviso preventivo de confirmação.
- **Avaliações Contínuas por Aulas (suporta várias na mesma matéria)**:
  - Divida o valor da avaliação (ex.: `CADERNO – 40 pts`) automaticamente pelas aulas criadas (tema, data ou número);
  - Escolha rápida e protegida contra rolagem acidental do mouse: **Atendeu Plenamente (100%)**, **Atendeu Parcialmente (50%)**, **Não Atendeu (0%)** e **Ausente (0%)**;
  - **Recolhimento individual ou em grupo**: recolha apenas uma aula já preenchida clicando no cabeçalho dela (ou recolha/expanda o grupo todo com animação suave estilo baralho) e reabra tudo com 1 clique;
  - **Memória automática**: o ADAS memoriza exatamente quais avaliações contínuas (e aulas individuais) você deixou recolhidas ou expandidas ao trocar de matéria ou fechar e abrir o programa!
- **Situação automática em 3 faixas**:
  - `0` a `39,99` → **REPROVADO**
  - `40` a `59,99` → **RECUPERAÇÃO**
  - `60` a `100` → **APROVADO**

<p align="center">
  <img src="docs/screenshots/04_lista_notas_claro.png" alt="Lista de Notas - Modo Claro com Recolhimento Individual" width="90%" />
</p>

<p align="center">
  <img src="docs/screenshots/05_lista_notas_escuro.png" alt="Lista de Notas - Modo Escuro com Nome do Aluno Fixo" width="90%" />
</p>

---

### 4. Soft Skills (20 pontos) em 4 Modos Flexíveis
Escolha o modo ideal para cada Unidade Curricular com 1 clique:
1. **Manual**: digite a nota diretamente de `0` a `20`.
2. **Automática**: proporcional às demais notas (`(outras notas ÷ 80) × 20`).
3. **Criteriosa**: avalie os **8 indicadores socioemocionais** (*Assiduidade e Pontualidade*, *Responsabilidade*, *Postura Ética, Respeito e Confiança*, *Segurança*, *Comunicação*, *Trabalho em Equipe e Liderança*, *Planejamento, Organização, Gestão do Recurso e Gestão de Tempo* e *Tomada de Decisão, Iniciativa e Criatividade* — divididos igualmente sobre o máximo de Soft Skills), com atalho *"Salvar e Próximo Aluno"*.
4. **Contínua**: vinculada automaticamente ao percentual obtido pelo aluno nas avaliações contínuas.

<p align="center">
  <img src="docs/screenshots/06_soft_skills_criteriosa.png" alt="Avaliação Criteriosa de Soft Skills" width="72%" />
</p>

---

### 5. Relatórios em PDF (`Simplificado` ou `Detalhado`), Backup e Auto-Atualização
- **Salvar PDF (`📄`) com escolha de modelo**:
  - **Simplificado**: relatório limpo e direto somente com a tabela principal de notas, total, situação e evadidos destacados em vermelho no final.
  - **Detalhado**: inclui a tabela principal + o detalhamento aula por aula de todas as avaliações contínuas.
- **Backup em 1 clique (`💾`)**: exporte ou importe suas turmas em um único arquivo `.adas` para transferir entre computadores, ou limpe os dados de um PC compartilhado.
- **Auto-Atualização Opcional**: ao abrir com internet, o ADAS faz **uma única verificação silenciosa** no GitHub. Quando houver novidade, exibe um botão verde discreto **`✨ Nova Versão Disponível`** com o resumo das melhorias — você decide se atualiza agora ou depois!

<p align="center">
  <img src="docs/screenshots/07_pdf_simplificado_detalhado.png" alt="Escolha do Modelo de Relatório em PDF" width="60%" />
</p>

---

## Para Desenvolvedores (Rodar pelo Código-Fonte)

```bash
git clone https://github.com/3olinha/ADAS-SENAI.git
cd ADAS-SENAI
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python src/main.py
```

Para gerar o executável portátil `ADAS.exe`:
```powershell
powershell -ExecutionPolicy Bypass -File .\build_exe.ps1
```

---

## Colaboradores

Agradecimento especial aos docentes que colaboraram com ideias, sugestões pedagógicas e validações reais em sala de aula:
- **Prof.ª Karen Hayron** — sugestão e especificação da fórmula de Média Ponderada normalizada (`20% Soft + 80% Hard`).

---

## Aviso Institucional

*Este é um projeto independente desenvolvido por docente (**Tiago Bolinha**) com finalidade exclusivamente educacional e de apoio pedagógico. Não se trata de um software oficial da CNI ou do SENAI. Todos os nomes, códigos e empresas exibidos nas capturas de tela desta documentação são 100% fictícios.*
