# Eyes 0.2.3 — Комплект развёртывания (Helm / Argo CD / Docker Compose)

Чистый репозиторий манифестов и документации для развёртывания платформы **Eyes 0.2.3** (`linux/amd64`) в закрытом корпоративном контуре. Не содержит исходного кода продукта, бинарных архивов и секретов — подходит для прямого импорта во внутренний Git / GitOps (Argo CD).

- **Интерактивный конфигуратор установки (веб-страница):** [**Открыть `INSTALL.html` в браузере**](https://yigittushka.github.io/eyes-releases/INSTALL.html) *(в закрытом контуре после `git clone` просто откройте локальный файл `INSTALL.html` — работает офлайн без внешних запросов)* — он проверит пререквизиты, соберёт `eyes-site.yaml` под ваш контур и подставит адреса во все команды.
- **Полное руководство по установке и ИБ:** [`INSTALL.md`](INSTALL.md)
- **Справочник всех параметров Helm-чарта:** [`HELM-VALUES.md`](HELM-VALUES.md)
- **Автосканирование JVM (`eyes-scanner` в K8s / Docker / VM / Jenkins):** [`manifest-scanning.md`](manifest-scanning.md)
- **Интеграция в CI/CD пайплайны:** [`ci/README.md`](ci/README.md)
- **Инвентаризация Argo CD:** [`argocd-inventory.md`](argocd-inventory.md)
- **Офлайн-архив `eyes-0.2.3-amd64.tar.gz` (для air-gap без зеркала реестра):** вкладка [**Releases (`v0.2.3`)**](../../releases/tag/v0.2.3)

---

## Верифицированные OCI-образы релиза `0.2.3` (`linux/amd64`)

| Компонент | Образ (в зеркале реестра) | Digest (`sha256`) | Профиль контейнера |
|---|---|---|---|
| Платформа | `<registry-mirror>/yigitturdeiv/eyes-platform:0.2.3` | `sha256:98f44e9eec44dd5f1ab405d6d0da89917edc6987bf7c197e8a5e53e038ae7acc` | Distroless Native, `UID 10001`, без `sh`/JDK |
| Веб-консоль | `<registry-mirror>/yigitturdeiv/eyes-console:0.2.3` | `sha256:9b6ca9974372a10869b3aad5df72b8a6bfa05e30c6e54a22a5594ac5e2f1025a` | Nginx unprivileged, `UID 101`, офлайн `/docs.html` |
| Сканер и раннер | `<registry-mirror>/yigitturdeiv/eyes-scanner:0.2.3` | `sha256:e5ebcc2043ddcee919c501ffa0070c4f1b142b6d3f5e8467eb2775cd2cadcb31` | Distroless, `UID 10001`, `eyes-runner` + `jvm/go/dotnet/python` |

---

## Быстрая установка из корпоративного зеркала реестра (5 шагов)

### 1. Склонировать репозиторий во внутренний контур
Импортируйте этот репозиторий во внутренний Git организации (или на бастион с `helm` и `kubectl`).

### 2. Собрать `eyes-site.yaml` и проверить `images.values.yaml`
1. Откройте [**конфигуратор `INSTALL.html`**](https://yigittushka.github.io/eyes-releases/INSTALL.html) (или локальный файл `INSTALL.html`) → вкладка **Kubernetes + Helm** (или **Argo CD**), выберите **Источник образов → `Зеркало реестра (без tar.gz)`**, укажите `<registry-mirror>/yigitturdeiv`, адрес пустой PostgreSQL 15+, домен Ingress и опции контура (корневой CA, сегменты VLAN/DMZ) и скачайте `eyes-site.yaml`.
2. Если ваше зеркало сохраняет манифесты Docker Hub без переупаковки — используйте готовый [`images.values.yaml`](images.values.yaml). Если зеркало меняет digest при импорте — выполните команду из **Шага 1** конфигуратора `INSTALL.html`, чтобы перезаписать `images.values.yaml` фактическими `@sha256` из вашего реестра.

### 3. Создать Secret в Kubernetes и установить Helm-чарт
```bash
export NS="eyes"
kubectl create namespace "$NS" --dry-run=client -o yaml | kubectl apply -f -

# 1. Доступ к пустой PostgreSQL 15+ платформы (Flyway выполнит миграции при старте)
kubectl -n "$NS" create secret generic eyes-database \
  --from-literal=username="eyes" \
  --from-literal=password="<пароль-бд-платформы>"

# 2. Пароль первичного администратора консоли
kubectl -n "$NS" create secret generic eyes-admin \
  --from-literal=password="<стойкий-пароль-админа>"

# (Опционально) Корпоративный корневой CA для внутреннего TLS:
kubectl -n "$NS" create configmap corp-root-ca \
  --from-file=corp-ca.pem=/path/to/corp-root-ca.pem

# Сухая проверка схемы и установка
helm template eyes ./deploy/helm/eyes -n "$NS" -f eyes-site.yaml -f images.values.yaml > /dev/null
helm upgrade --install eyes ./deploy/helm/eyes \
  --namespace "$NS" --create-namespace \
  -f eyes-site.yaml -f images.values.yaml --wait
```

### 4. Войти в консоль и активировать ключ Ultra
Откройте `https://<домен-eyes>`, войдите под `admin`, перейдите в **Настройки → Перейти в Ultra**, вставьте содержимое выданного `license.key` и нажмите **Активировать** (ключ сохраняется в PostgreSQL платформы для всех реплик; сам файл `license.key` в Git не коммитится).

### 5. Подключить источники стендов и `eyes-scanner:0.2.3`
1. В **Подключения → Источники → Добавить подключение** подключите в read-only режиме **Kubernetes** (`стенд=namespace`), **Config Server**, **БД сервисов**, **Kafka**, **трассы**.
2. Подключите сканирование кода из `<registry-mirror>/yigitturdeiv/eyes-scanner:0.2.3`:
   - **Фоновое автосканирование JVM:** включите в **Подключения → Источники → Автосканирование** режим `Linux / VM`, выпустите ключ раннера и запустите 1 реплику `eyes-scanner:0.2.3 listen --parallel 2` в Kubernetes `Deployment` или Docker на ВМ (готовые шаблоны — в [`manifest-scanning.md`](manifest-scanning.md)).
   - **Или шаг в CI/CD пайплайне:** выпустите `EYES_TOKEN` в **Манифесты из CI/CD** и вызывайте `eyes-scanner:0.2.3 publish` / `publish-build` (примеры — в [`ci/README.md`](ci/README.md)).

---

## Альтернатива: быстрый пилот на одной ВМ (Docker Compose)

Используйте [`compose.yaml`](compose.yaml) и вкладку **Docker Compose → `Зеркало реестра (docker pull)`** в [**конфигураторе `INSTALL.html`**](https://yigittushka.github.io/eyes-releases/INSTALL.html) (подробно — в [`INSTALL.md` § 5](INSTALL.md#5-вариант-для-быстрого-пилота-docker-compose)).
