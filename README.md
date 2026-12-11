<p align="center">
  <img src="assets/adas_icon.png" alt="Ícone ADAS" width="110" />
</p>

<h1 align="center">ADAS – Acompanhamento de Alunos do SENAI</h1>

<p align="center">
  <b>Organize turmas, Unidades Curriculares, avaliações contínuas, Soft Skills e relatórios em PDF em poucos cliques — sem fórmulas quebradas no Excel e sem instalar nada!</b>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-004A8F?style=for-the-badge&logo=windows" alt="Windows 10/11" />
  <img src="https://img.shields.io/badge/Portátil-PC%20ou%20Pendrive-15803D?style=for-the-badge" alt="Portátil" />
  <img src="https://img.shields.io/badge/Tema-Claro%20%26%20Escuro-F25C05?style=for-the-badge" alt="Claro e Escuro" />
  <img src="https://img.shields.io/badge/Versão-v0.6.1--Beta-2563EB?style=for-the-badge" alt="Versão v0.6.1-Beta" />
</p>

> **Versão Beta de Testes (`v0.6.1-Beta`)**: Esta versão já está pronta para uso prático e validação com docentes. Assim que concluirmos esta rodada de testes, publicaremos a versão oficial de lançamento (`v1.0.0`) — e quem estiver usando a Beta receberá automaticamente o aviso verde de atualização dentro do próprio programa!

---

## Por que usar o ADAS?

O **ADAS** nasceu na prática da sala de aula para substituir planilhas trabalhosas e sujeitas a erros por um programa **limpo, rápido e intuitivo** feito sob medida para a rotina do docente:

- **Zero instalação**: basta baixar o `ADAS.exe` e dar dois cliques em qualquer computador com **Windows 10 ou 11**.
- **100% Portátil (Modo Híbrido Inteligente)**:
  - No **computador pessoal**: salva seus dados com segurança no Windows, mantendo sua pasta limpa apenas com o `ADAS.exe`.
  - No **pendrive**: detecta automaticamente o pendrive, grava os dados dentro dele e **não deixa nenhum rastro** no computador da sala de aula!
- **Compartilhamento seguro**: ao enviar o arquivo `ADAS.exe` para outro professor, o programa abre **totalmente em branco** (nenhum dado pessoal viaja dentro do executável).

---

## Como baixar e começar em 1 minuto

1. Acesse a aba **[Releases (Última Versão)](https://github.com/3olinha/ADAS-SENAI/releases/latest)**.
2. Baixe o arquivo **`ADAS-v0.6.1-Beta-Windows.zip`**.
3. Extraia o arquivo **`ADAS.exe`** para a pasta que preferir (Área de Trabalho ou Pendrive).
4. Dê dois cliques em **`ADAS.exe`** e pronto!

> **Nota sobre o aviso do Windows (SmartScreen):** Como o ADAS é um projeto docente gratuito sem certificado comercial pago, na primeira execução o Windows pode exibir *"O Windows protegeu o computador"*. Basta clicar em **Mais informações → Executar assim mesmo**. Todo o código-fonte está aberto neste repositório para total transparência.

---

## Principais Recursos

### 1. Gestão de Turmas e Código do Evento
- **Importação direta do Portal do Docente (`.xls` / `.xlsx`)**: preenche automaticamente o **Nome do Curso**, o **Turno** e todos os estudantes (sempre editáveis).
- **Cadastro Manual de Alunos**: o diário ainda não saiu? Digite os nomes ou use **Colar lista** (vários nomes de uma só vez). Quando o `.xls` oficial ficar pronto depois, basta importar em *Editar Turma* — todas as notas já lançadas são preservadas automaticamente!
- **Código do Evento**: campo dedicado para localizar a turma rapidamente junto à coordenação (visível nos cartões, cabeçalhos e PDFs).
- **Remoção de aluno desistente/evadido**: remova com 2 cliques (com confirmação de segurança) e os contadores se ajustam na hora.

<p align="center">
  <img src="docs/screenshots/01_tela_inicial.png" alt="Tela Inicial - Minhas Turmas" width="90%" />
</p>

---

### 2. Organização por Unidades Curriculares (Matérias)
- Cada turma agrupa quantas **Unidades Curriculares** você ministrar ao longo do curso, mantendo os mesmos estudantes e avaliações independentes por matéria.
- Resumo instantâneo em cada cartão: pontos distribuídos (`100/100`), **Aprovados**, **Recuperação** e **Reprovados**.

<p align="center">
  <img src="docs/screenshots/02_unidades_curriculares.png" alt="Unidades Curriculares da Turma" width="90%" />
</p>

---

### 3. Lista de Notas Inteligente (Claro e Escuro)
- **Total controlado em 100 pontos**: `Soft Skills (20 pts)` fixa + avaliações personalizadas criadas pelo docente (Trabalho, Caderno, Prova, Workshop, Vídeo, etc.).
- **Avaliação Contínua por Aulas (com animação estilo baralho)**:
  - Divida o valor da avaliação (ex.: `CADERNO – 40 pts`) automaticamente pelas aulas lançadas (tema, data ou número);
  - Escolha rápida e protegida contra rolagem acidental do mouse: **Atendeu Plenamente (100%)**, **Atendeu Parcialmente (50%)**, **Não Atendeu (0%)** e **Ausente (0%)**;
  - Cada aula ganha uma cor própria e você pode **expandir ou recolher** as colunas suavemente quando quiser!
- **Situação automática em 3 faixas**:
  - `0` a `39,99` → **REPROVADO**
  - `40` a `59,99` → **RECUPERAÇÃO**
  - `60` a `100` → **APROVADO**

<p align="center">
  <img src="docs/screenshots/03_lista_notas_claro.png" alt="Lista de Notas - Modo Claro" width="90%" />
</p>

<p align="center">
  <img src="docs/screenshots/04_lista_notas_escuro.png" alt="Lista de Notas - Modo Escuro" width="90%" />
</p>

---

### 4. Soft Skills (20 pontos) em 4 Modos Flexíveis
Escolha o modo ideal para cada Unidade Curricular com 1 clique:
1. **Manual**: digite a nota diretamente de `0` a `20`.
2. **Automática**: proporcional às demais notas (`(outras notas ÷ 80) × 20`).
3. **Criteriosa**: avalie os **5 indicadores socioemocionais observáveis** (*Trabalho em equipe*, *Responsabilidade/Organização*, *Segurança e Ética*, *Comunicação técnica* e *Proatividade/Autonomia* — 4 pontos cada), com atalho *"Salvar e Próximo Aluno"*.
4. **Contínua**: vinculada automaticamente ao percentual obtido pelo aluno nas avaliações contínuas.

<p align="center">
  <img src="docs/screenshots/05_soft_skills_criteriosa.png" alt="Avaliação Criteriosa de Soft Skills" width="75%" />
</p>

---

### 5. Relatórios em PDF, Backup e Auto-Atualização Opcional
- **Salvar PDF (`📄`)**: gera relatórios profissionais em A4 Paisagem com cabeçalho da turma, Código do Evento, tabela de notas colorida, detalhamento das aulas contínuas e resumo de aprovação.
- **Backup em 1 clique (`💾`)**: exporte/importe suas turmas em um único arquivo `.adas` para levar a outro computador, ou limpe os dados de um PC compartilhado.
- **Atualização Inteligente e Opcional**: ao abrir com internet, o ADAS faz **uma única verificação silenciosa** no GitHub. Havendo novidade, exibe um discreto botão verde **`✨ Nova Versão Disponível`** no topo mostrando o que mudou — você decide se quer atualizar agora ou depois!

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

## Aviso Institucional

*Este é um projeto independente desenvolvido por docente (**Tiago Bolinha**) com finalidade exclusivamente educacional e de apoio pedagógico. Não se trata de um software oficial da CNI ou do SENAI. Os nomes exibidos nas capturas de tela desta documentação são 100% fictícios.*
