# Anno 2070 - Production Statistics Overlay (Ctrl+Q)

Projeto de mod/overlay em tempo real para **Anno 2070**, trazendo a funcionalidade de Visão Geral de Produção e Consumo por Minuto (inspirado no atalho `Ctrl + Q` do Anno 1800).

---

## 🎯 Objetivo
- **Cálculo de Consumo:** Rastrear a população de cada classe (Ecos, Tycoons, Techs) por ilha e calcular a demanda de bens de consumo em toneladas/minuto.
- **Cálculo de Produção:** Identificar todas as construções produtivas ativas, considerando status de funcionamento, produtividade e modificadores ecológicos (Eco-Balance).
- **Balanço em Tempo Real:** Exibir o saldo líquido ($\text{Produção} - \text{Consumo}$) em verde/vermelho com taxas por minuto.
- **Modos de Exibição:** Alternar entre visão da **Ilha Atual Selecionada** e visão **Global (Todo o Império)**.
- **Overlay In-Game:** Acionável via atalho de teclado global (ex: `Ctrl + Q`), com fundo translúcido para rápida consulta sem sair do jogo.

---

## 🏗️ Arquitetura do Projeto

1. **`core/data/`**: Tabelas de constantes de consumo e produção (`goods.json`, `population.json`) para o jogo base e expansão *Deep Ocean*, com validador em `loader.py`.
2. **`core/reader/`**: Módulo de leitura de memória do processo `Anno5.exe` (`memory_reader.py` + `offsets.json`) com fallback automático para `mock_reader.py` (`mock_state.json`).
3. **`core/calculator/`**: Motor matemático (`engine.py`) que processa as estatísticas instantâneas de balanço por ilha e global.
4. **`ui/overlay/`**: Interface gráfica transparente / overlay desacoplado (`window.py`) com atalho global `Ctrl+Q` (`hotkey.py`).

---

## 🚀 Como Executar

1. **Atalho rápido (Windows):** Dê um duplo clique em `run_overlay.bat` (abre sem janela de terminal).
2. **Via terminal:**
   ```powershell
   .\.venv\Scripts\python.exe main.py
   ```
3. **Testes automatizados:**
   ```powershell
   .\.venv\Scripts\python.exe -m pytest -v
   ```

## 🎮 Uso In-Game & Calibração do `Anno5.exe`

- Configure o jogo em **Janela sem Bordas (Borderless Windowed)** para que o overlay apareça sobre a tela.
- Pressione **`Ctrl + Q`** para exibir ou ocultar o overlay a qualquer momento.
- Enquanto os ponteiros de memória em `core/reader/offsets.json` estiverem com `"calibrated": false`, o overlay exibe os dados de `core/reader/mock_state.json` (badge **MOCK / TESTE**).
- Quando abrir o Anno 2070, rode `.\.venv\Scripts\python.exe tools\probe_process.py` para verificar o acesso ao processo `Anno5.exe` e iniciar a calibração dos offsets da sua versão.
