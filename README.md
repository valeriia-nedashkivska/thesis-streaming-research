# Дослідження методів потокової передачі даних у системах реального часу

Експериментальний стенд і програмне забезпечення кваліфікаційної роботи магістра
(ХНЕУ ім. С. Кузнеця, спеціальність F3 «Комп'ютерні науки»).

Порівнюються три методи потокової передачі даних між мікросервісами:

- **WebSocket** (TCP, `wss://`);
- **gRPC streaming** (HTTP/2, Protobuf);
- **WebTransport** (QUIC / HTTP-3, бібліотека aioquic).

Усі методи реалізовано симетрично: єдиний контракт Protobuf (`proto/benchmark.proto`),
однакові сценарії обміну та єдиний набір сертифікатів TLS.

## Структура репозиторію

| Шлях | Призначення |
|---|---|
| `proto/` | контракт Protobuf |
| `servers/ws_server`, `servers/grpc_server`, `servers/wt_server` | три сервери; метрики Prometheus на портах 9102, 9101, 9103 |
| `loadgen/` | генератор навантаження; кожен прогін записує CSV з часом кожного повідомлення |
| `scripts/netem.py` | профілі мережевих збурень (`tc netem`) |
| `scripts/run_matrix_diploma.py` | матриця експерименту (10 комірок × 3 методи × N повторів) |
| `scripts/aws_experiment.py` | керування стендом AWS: створення, розгортання, запуск, збір, знищення |
| `scripts/gen_certs.py` | генерація самопідписаного сертифіката TLS |
| `infra/aws/` | Terraform-опис стенда та скрипти для вузлів |
| `analysis/recompute_diploma.py` | перцентилі, пропускна здатність, кластерний бутстреп |
| `analysis/model_diploma.py`, `analysis/simulation/` | калібрування та імітаційна модель M/G/1, оцінка ємності M/G/c |
| `analysis/plots_diploma.py`, `analysis/diagram_*.py` | рисунки |
| `broker/` | навчання (`decision_tree.py`) і застосування (`policy.py`) адаптивного брокера |
| `analysis/figs/final_v2/` | отримані таблиці, правила дерева, модель брокера та рисунки |

## Фіксовані умови експерименту

| Параметр | Значення |
|---|---|
| Хмара, регіон | AWS, `eu-north-1` (Стокгольм) |
| Вузли | 2 × `c6i.xlarge` (4 vCPU, 8 ГБ), одна VPC і підмережа |
| ОС | Ubuntu 24.04 LTS, образ `ami-06fb1802e2b757f09` (`ubuntu-noble-24.04-amd64-server-20261023`) |
| Мережевий інтерфейс | `ens5` |
| Профілі netem (на обох вузлах) | `lan` 0 / 0 / 0; `regional` 20 мс / ±5 мс / 0,1 %; `lossy` 40 мс / ±10 мс / 1 % |
| Сценарії | `echo`, `server_stream`, `bidirectional` |
| Комірки | echo: n ∈ {10, 50, 100} при b = 256 Б; n = 10 при b ∈ {64, 4096, 16384} Б; server_stream і bidirectional: n ∈ {10, 50}, b = 256 Б |
| Частота | f = 100 Гц на одне з'єднання |
| Фази прогону | рознесений старт у межах прогріву; прогрів 3 с, вимірювання 12 с, охолодження 2 с, пауза 1 с |
| Повтори | 5 (разом 450 прогонів) |
| Бюджет p99 | 10 / 100 / 300 мс для lan / regional / lossy |
| Бутстреп | 3000 ресемплів, seed 42, 95 % інтервал, одиниця ресемплінгу — прогін |
| Брокер | `DecisionTreeClassifier(max_depth=4, random_state=0)`, гістерезис max(3 мс, 10 %), інкумбент WebSocket |

Terraform за замовчуванням обирає найновіший образ Ubuntu 24.04. Для точного відтворення
використовуйте образ, наведений у таблиці.

## Вимоги

- обліковий запис AWS і налаштований AWS CLI (`aws configure`);
- Terraform 1.x (перевірено на 1.17.0);
- Python 3.12+ локально; на вузлах використовується системний `python3` Ubuntu 24.04;
- `ssh` і `scp` у `PATH`.

```bash
python -m venv .venv
.venv/Scripts/activate        # Windows
source .venv/bin/activate     # Linux / macOS
pip install -r requirements.txt
```

## Підготовка

1. Згенерувати код Protobuf:

   ```powershell
   ./generate_proto.ps1
   ```

   або в Linux / macOS:

   ```bash
   mkdir -p shared/generated && touch shared/generated/__init__.py
   python -m grpc_tools.protoc --proto_path=proto --python_out=shared/generated \
       --grpc_python_out=shared/generated --pyi_out=shared/generated proto/benchmark.proto
   sed -i 's/^import benchmark_pb2/from . import benchmark_pb2/' shared/generated/benchmark_pb2_grpc.py
   ```

2. Згенерувати сертифікат TLS:

   ```bash
   python scripts/gen_certs.py
   ```

3. За потреби обмежити доступ SSH до власної IP-адреси: змінна `allowed_ssh_cidr`
   у `infra/aws/variables.tf` (за замовчуванням `0.0.0.0/0`).

## Запуск експерименту

```bash
python scripts/aws_experiment.py apply      # створити стенд (Terraform)
python scripts/aws_experiment.py deploy     # скопіювати код на вузли та встановити залежності
python scripts/aws_experiment.py run        # запустити 450 прогонів у фоні
python scripts/aws_experiment.py status     # переглянути прогрес
python scripts/aws_experiment.py collect    # завантажити результати в analysis/results/full_run_diploma
python scripts/aws_experiment.py destroy    # видалити всі ресурси AWS
```

Повний цикл триває близько 2,5 год. Бюджетний ліміт задано змінною `budget_limit`
(20 USD). **Після завершення обов'язково виконайте `destroy`.**

Під час `run` на клієнтському вузлі виконується `infra/aws/orchestrate.sh`: запуск серверів,
послідовне застосування профілів netem, матриця прогонів і одноразовий знімок метрик
Prometheus у файл `_server_metrics_raw.txt`.

## Аналіз

Команди виконуються з кореня репозиторію в такому порядку:

```bash
python -m analysis.recompute_diploma
python -m analysis.model_diploma
python -m analysis.plots_diploma
python -m broker.decision_tree
python -m analysis.diagram_infra
python -m analysis.diagram_broker
```

## Відповідність результатів таблицям і рисункам роботи

| Результат у роботі | Файл у `analysis/figs/final_v2/` |
|---|---|
| Рис. 2.1, 2.2 | `fig_broker_algorithm.png`, `fig_broker_integration.png` |
| Рис. 3.1 | `fig_aws_infra.png` |
| Рис. 3.2 | `fig_latency_by_load.png` |
| Рис. 3.3 | `fig_latency_percentiles_v2.png` |
| Рис. 3.4 | `fig_payload_sweep.png` |
| Рис. 3.5 | `fig_scenario_compare.png` |
| Рис. 3.6 | `fig_cdf_by_profile.png` |
| Рис. 3.7, табл. 3.3 | `fig_throughput_v2.png`, `table_summary_diploma.csv` (стовпець `tput_mean`) |
| Табл. 3.2 | `table_best_method_diploma.csv` |
| Табл. 3.4 | `table_service_diploma.csv` |
| Табл. 3.5, рис. 3.8 | `table_sim_diploma.csv`, `fig_sim_sweep_v2.png` |
| Рис. 3.9 | `fig_capacity_v2.png` |
| Табл. 3.6, рис. 3.10 | `table_broker.csv`, `fig_broker.png` |
| Табл. 3.7, 3.8 | `table_broker_by_profile.csv` |
| Табл. 3.9 | `table_broker_importance.csv` |
| Правила дерева | `broker_tree_rules.txt`, модель `broker_model.joblib` |

## Дані

Сирі CSV усіх 450 прогонів (близько 740 МБ, архів `results.tgz` близько 180 МБ) розміщено
окремо як файл релізу. Розпакуйте архів у `analysis/results/` і виконайте кроки розділу «Аналіз».
Знімок серверних метрик `analysis/results/full_run_diploma/_server_metrics_raw.txt`
зберігається в репозиторії.

## Автор

Недашківська Валерія Віталіївна, ХНЕУ ім. С. Кузнеця.
Науковий керівник — к.т.н., доцент Голубничий Дмитро Юрійович.
