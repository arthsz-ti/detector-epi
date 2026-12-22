# Detector de EPI

A webcam olha a pessoa, um modelo YOLO procura os EPIs (Equipamentos de Proteção Individual) e o painel diz se ela tem tudo o que o cargo exige.

![Menu de escolha do cargo](docs/menu.png)

![Painel com os EPIs conferidos](docs/painel.png)

Tudo roda no próprio computador. A imagem não é gravada nem enviada.

## Como funciona

1. Você escolhe o cargo.
2. O modelo procura os EPIs em cada quadro da câmera.
3. Um EPI só é confirmado depois de aparecer em vários quadros seguidos. Isso evita liberar por um acerto isolado.
4. O painel mostra **ACESSO LIBERADO**, **CONFERINDO...** ou **ACESSO BLOQUEADO**, com a lista do que falta.
5. Quando a pessoa sai, a decisão entra no [histórico](#histórico).

| Cargo | EPIs obrigatórios |
|---|---|
| Laboratório | Luvas, óculos |
| Eletricista | Capacete, colete, óculos |
| Produção | Capacete, colete, luvas |
| Produção química | Luvas, máscara, óculos |
| Soldador | Capacete, luvas, óculos |

A regra é um exemplo. Mude em `EPIS_POR_CARGO`, no `detector_epi.py`.

## Rodar

Precisa de Python 3.10 ou mais novo e de uma webcam.

```bash
python -m venv .venv
.venv\Scripts\activate          # no Linux ou Mac: source .venv/bin/activate
pip install -r requirements.txt
python detector_epi.py
```

No Linux, instale também o `python3-tk`.

O modelo treinado não vem no repositório. Coloque o seu em `modelo/epi.pt`: um modelo de detecção da Ultralytics com estas classes, nesta ordem: capacete, colete, luvas, mascara, oculos. Para treinar um, veja o [guia da Ultralytics](https://docs.ultralytics.com/modes/train/).

| Opção | Para que serve |
|---|---|
| `--cargo Soldador` | Pula a tela de escolha |
| `--camera 1` | Usa outra câmera |
| `--video arquivo.mp4` | Usa um vídeo no lugar da câmera |
| `--fullscreen` | Abre em tela cheia |
| `--som` | Toca um bipe quando falta EPI e quando libera |

Teclas: **R** registra a situação de agora no histórico, **F** liga e desliga a tela cheia, **Q** volta ao menu. O botão **AJUDA** do menu explica as cores e o que fazer quando algo não é visto.

## Histórico

O botão **HISTÓRICO** do menu mostra as conferências, com totais, filtros por período, cargo e situação, e os EPIs que mais faltam.

![Histórico com totais, lista de conferências e os EPIs que mais faltam](docs/historico.png)

- Cada pessoa vira uma linha, gravada 2 segundos depois que ela sai da câmera. Vale o melhor momento dela.
- Quem passa sem **nenhum** EPI não é percebido, porque o modelo procura EPIs e não pessoas. Nesse caso, aperte **R**.
- Ficam gravados só a data, o cargo, a situação e o que faltou. Não há imagem nem nome.
- Se o banco cair, a conferência continua e a tela avisa que não gravou.

### Trocar o banco

Sem configurar nada, o histórico fica em `historico.db`, um arquivo SQLite. Para usar PostgreSQL:

```bash
pip install "psycopg[binary]"
export DATABASE_URL=postgres://usuario:senha@servidor:5432/epi    # no Windows: set DATABASE_URL=...
python detector_epi.py
```

As tabelas são criadas ao abrir. Nenhum código muda, e os testes rodam nos dois bancos a cada envio. Os registros antigos continuam no arquivo SQLite. Todo acesso ao banco passa por `historico.py`.

## Estrutura

| Arquivo | O que tem |
|---|---|
| `detector_epi.py` | Câmera, painel, menu e Ajuda |
| `filtro.py` | Regras de confirmação e de quando registrar, sem câmera nem tela |
| `historico.py` | Banco do histórico |
| `tela_historico.py` | Janela do histórico |
| `cores.py` | Paleta |
| `modelo/` | Onde entra o modelo treinado (`epi.pt`), que não vem no repositório |
| `testes/` | Testes das regras, do histórico e da janela: `python -m unittest` |

## Limites

O modelo erra, principalmente com pouca luz, mãos pequenas na imagem e gente de lado. O painel junta os EPIs de todos que aparecem, então deixe uma pessoa por vez. Roupa amarela pode ser confundida com colete. Ele ajuda na conferência, mas não substitui uma pessoa nem libera uma catraca sozinho. Não há medição de acerto publicada: para isso é preciso um conjunto de fotos separado do treino.

## Segurança

Só use um arquivo `.pt` de origem conhecida: ele pode executar código ao ser aberto.

A lista do que foi conferido está em [docs/SEGURANCA.md](docs/SEGURANCA.md).

## Cores

Azul `#2563EB` para ação, azul-marinho `#0B1324` no cabeçalho e cinza-azulado no fundo. Verde, âmbar e vermelho são só para status.

## Licença

AGPL-3.0, a mesma da [Ultralytics](https://github.com/ultralytics/ultralytics), biblioteca usada para treinar e rodar o modelo.

A imagem do painel é uma ilustração feita para este projeto, sem foto de ninguém. As caixas e porcentagens são o resultado real do detector sobre ela, mas não medem o acerto com pessoas.
