# EFD Recibos Bot

## Sobre
Este projeto e uma automacao que fiz para ajudar minha esposa em um trabalho chato (o famoso "trabalho corno" do trabalho dela).

O bot abre o **EFD Contribuicoes**, localiza arquivos `.TXT` e `.REC` por empresa para a competencia escolhida (`MMYYYY`), gera o recibo e salva em PDF automaticamente.

## O que ele faz
- Abre uma tela para selecionar:
  - executavel `SpedContribuicoes.exe`
  - pasta raiz das empresas
  - pasta destino dos recibos
  - mes e ano
- Ativa o Java Access Bridge do EFD
- Fecha instancias antigas do EFD e abre novamente
- Processa cada empresa encontrada
- Gera PDFs de recibo por empresa
- Cria um historico `.txt` com sucesso/falha por empresa

## Estrutura esperada dos arquivos
Dentro da pasta raiz (fonte), cada empresa deve estar em uma subpasta propria.

Exemplo:

```text
PastaEmpresas/
  Empresa A/
    .../042026.TXT
    .../042026.REC
  Empresa B/
    .../042026.TXT
    .../042026.REC
```

Regra: para cada empresa, o bot procura os arquivos com nome exatamente `MMYYYY.TXT` e `MMYYYY.REC`.

## Requisitos
- Windows
- EFD Contribuicoes instalado
- Python 3.11+ (se for rodar pelo codigo)
- Dependencias Python:
  - `pyjab==1.1.7`

## Como rodar (opcao 1: pelo Python)
1. Abra o PowerShell na pasta do projeto.
2. (Opcional) Crie e ative um ambiente virtual.
3. Instale dependencias:

```powershell
pip install -r requirements.txt
```

4. Execute:

```powershell
python .\efd_poc_bridge.py
```

5. Na tela do bot, selecione:
- `SpedContribuicoes.exe`
- pasta das empresas
- pasta destino
- mes e ano

## Como rodar em outro PC (opcao 2: executavel pronto)
Este projeto ja tem build em `dist\EFDRecibosBot\EFDRecibosBot.exe`.

Passos:
1. Copie a pasta `dist\EFDRecibosBot` inteira para o outro PC.
2. Garanta que o EFD esteja instalado nesse PC.
3. Execute `EFDRecibosBot.exe`.
4. Preencha os campos da tela e inicie.

## Saida gerada
- Pasta com nome no formato:
  - `recibos gerados - AAAA-MM-DD - MMYYYY`
- Arquivos PDF por empresa:
  - `Nome da Empresa - MMYYYY.pdf`
- Arquivo de historico:
  - `recibos gerados - AAAA-MM-DD - MMYYYY.txt`

## Observacoes importantes
- O bot interage com interface grafica, entao nao use o mouse/teclado durante a execucao.
- Se layout/atalhos do EFD mudarem em atualizacoes futuras, pode ser necessario ajustar o script.
- Se um `.TXT` ou `.REC` estiver faltando, a empresa e registrada no historico como pendente/erro.
