# Установка и запуск Eyes

Руководство для инженеров эксплуатации и ИБ: что входит в поставку, что подготовить до начала установки, как развернуть платформу в закрытом контуре без доступа в интернет и как проверить готовность.

> **Интерактивный конфигуратор:** откройте локальный [INSTALL.html](INSTALL.html) в браузере (офлайн, без внешних запросов) — он проведёт по чеклисту пререквизитов, соберёт валидный `eyes-site.yaml` под ваш контур и подставит адреса во все команды. Полный справочник параметров чарта — в [HELM-VALUES.md](HELM-VALUES.md).

Сверьте версию и ревизию в `release-native.json` распакованного архива. Для автоматического сбора нужны `readers/eyes-runner`, `manifest-scanning.md` и экран «Автосканирование» в консоли этой поставки. Если этих компонентов в вашей поставке нет, используйте прямую публикацию из CI/CD (§ 6) или запросите комплект с автоматическим сбором. Номер версии сам по себе не подтверждает наличие этой функции.

### Когда выбрать способ сбора манифестов

**До деплоя** откройте [INSTALL.html](INSTALL.html) и выберите исполнителей в блоке «Где собирать манифесты JVM». Выбор определяет необходимые сетевые доступы и секреты. Можно пропустить этот этап и вернуться к нему после установки. По умолчанию оба сценария выключены.

**После входа** откройте **Подключения → Автосканирование**. Загрузите `eyes-scan-plan.json` из мастера или выберите значения вручную. Режимы запуска действуют на всю установку. Переустановка для смены исполнителя не требуется.

В обновлённом чарте режим доступа по умолчанию — `scanner.registryMode: local`. Для анонимного pull по HTTPS совместимые версии платформы, консоли и исполнителей позволяют [выбрать реестры в консоли](manifest-scanning.md#выбор-реестров-в-консоли) после [перехода на platform](manifest-scanning.md#переход-с-локального-списка-и-возврат). В штатный чарт 0.2.17 поле `registryMode` не добавляйте. Импорт плана и запуск очереди не разрешают новые реестры.

| Режим | На стендах без манифеста | После публикации образа | Что подготовить |
|---|---|---|---|
| Всё на VM | Linux / VM | Linux / VM | Одна служба на VM и уведомление от реестра. Jenkins не требуется |
| Всё в Jenkins | Jenkins | Jenkins | Одна параметризованная джоба без расписания и уведомление после push |
| Смешанный | Linux / VM | Jenkins | Служба закрывает пропуски, Jenkins обрабатывает новые образы |
| Обратный смешанный | Jenkins | Linux / VM | Jenkins закрывает пропуски, служба обрабатывает новые образы |
| Только при выкладке | Linux / VM или Jenkins | Выключено | Чтение Kubernetes. Уведомление от реестра не требуется |
| Только до выкладки | Выключено | Linux / VM или Jenkins | При пропуске события потребуется его повторная отправка |

```text
1. Kubernetes API → Eyes                 2. Реестр или CI → Eyes
   Активные Pod и их imageID                Событие после push с digest
                   └──────────────┬───────────────┘
3. Eyes сверяет сервис и digest с каталогом манифестов
   ├─ Есть точное совпадение → повторное сканирование не нужно
   └─ Нет → одно задание на сервис и digest для всех стендов
4. Исполнитель определяется выбранным сценарием
   ├─ Linux / VM → eyes-runner listen ждёт работу по исходящему HTTPS
   └─ Jenkins ← Eyes вызывает джобу → eyes-runner drain забирает очередь
5. Раннер → реестр или Artifactory → JAR → eyes-reader-jvm → каталог Eyes
6. Kubernetes подтвердил версию → обновляются карта и прогресс стенда
```

Сканирование рассчитано на готовый JVM JAR и digest конкретной платформы. Для других стеков доступна прямая публикация поддерживаемыми сканерами. [Полная инструкция с примерами настройки раннера и уведомлений](manifest-scanning.md).

### С чего начать (выберите сценарий)

1. **Быстрый пилот на одной ВМ (5 минут, без Kubernetes):** перейдите сразу к [Разделу 5 (Docker Compose)](#5-вариант-для-быстрого-пилота-docker-compose) или откройте вкладку **Docker Compose** в [INSTALL.html](INSTALL.html).
2. **Штатная установка в Kubernetes (Helm / Argo CD):** проверьте [Раздел 3 (Пререквизиты)](#3-пререквизиты-подготовить-до-начала-деплоя) и выполните [Раздел 4 (Установка в Kubernetes)](#4-установка-в-kubernetes--helm-закрытый-контур) (готовый `eyes-site.yaml` можно скачать из [INSTALL.html](INSTALL.html)).
3. **После первого входа (источники, сканирование, лицензия и SSO):** следуйте [Разделу 6](#6-первые-шаги-после-открытия-консоли).

---

## 1. Состав поставки и варианты доставки в контур

Поставка поддерживает два способа доставки артефактов в контур:

1. **Через корпоративное зеркало OCI-реестра (AppSec → внутренний реестр/Artifactory, без архива `.tar.gz`):**
   - Образы `eyes-platform:0.2.21` и `eyes-console:0.2.21` проходят штатное ИБ-сканирование и зеркалируются во внутренний реестр организации. В архив 0.2.21 также входит `eyes-scanner:0.2.21`. Если используете сканер, проверьте и перенесите в зеркало все три образа.
   - Текстовые манифесты развёртывания (Helm-чарт `deploy/helm/eyes`, `values-quickstart.yaml`, `compose.yaml`, `INSTALL.html`) берутся напрямую из внутреннего Git-репозитория деплоя; файл `images.values.yaml` формируется из фактических дайджестов в зеркале одной командой (Шаг 1 в § 4). Загружать `.tar.gz` в raw-репозиторий и распаковывать бинарники на ВМ не требуется.
2. **Офлайн-комплект единым архивом `eyes-0.2.21-amd64.tar.gz` (изолированный контур без зеркала реестра):**
   - Архив распаковывается на бастионе, сверяется по `SHA256SUMS`, образы переносятся во внутренний реестр через `skopeo copy --preserve-digests` (или загружаются на пилотную ВМ через `docker load -i`).

| Артефакт (в зеркале / в архиве) | Назначение | Куда передаётся |
|---|---|---|
| `eyes-platform:0.2.21` / `platform-native.oci.tar` | Закрытый нативный OCI-образ бэкенда (`linux/amd64`, distroless, non-root UID `10001`, встроенные адаптеры PostgreSQL/Oracle/MySQL/SQL Server/ClickHouse/MongoDB) | Внутренний OCI-реестр |
| `eyes-console:0.2.21` / `console.oci.tar` | OCI-образ веб-консоли (`linux/amd64`, Nginx unprivileged, UID `101`, встроенная офлайн-справка `/docs.html`) | Внутренний OCI-реестр |
| `eyes-scanner:0.2.21` / `scanner.oci.tar` | Закрытый distroless OCI-образ сканеров и воркера (`linux/amd64`, UID `10001`, без shell: `eyes-runner`, роутер `eyes-scanner`, `eyes-reader-job.py`, движки `jvm`, `go`, `dotnet`, `python`, автоподхват CA из `/etc/eyes/ca`) | Внутренний OCI-реестр (для воркера в K8s/Docker и шагов CI) |
| `readers/` *(в архиве `.tar.gz`)* | Автономные файлы для запуска без контейнеров: `readers/eyes-scanner`, нативные ELF `eyes-reader-jvm`, `eyes-reader-go`, `eyes-reader-dotnet`, `eyes-reader-python.pyz` (Python 3.9+), офлайн-бандл `eyes-reader-typescript.tar.gz` (Node 22+) и `readers/ci/` | Опционально: bare-metal ВМ / CI-агенты без Docker (и Node 22+ для TypeScript) |
| `deploy/helm/eyes` / `eyes-0.2.21.tgz` | Helm-чарт (Kubernetes 1.30+, проверяет все ключи через `values.schema.json`) | Рабочее место `helm` / OCI-реестр / Argo CD |
| `images.values.yaml` | Зафиксированные `sha256`-дайджесты образов и `platform.nativeImage: true` | Передаётся в `helm` последним `-f` |
| `values-quickstart.yaml` | Минимальный шаблон конфигурации (`eyes-site.yaml`) | База для вашего `eyes-site.yaml` |
| `compose.yaml` | Быстрый запуск пилота на одном хосте (Docker Compose + встроенная PostgreSQL) | Пилотная ВМ / локальная проверка |
| `readers/eyes-runner`, `readers/ci/eyes-runner.service`, `readers/ci/eyes-cleanup.service`, `readers/ci/eyes-cleanup.timer`, `readers/ci/Jenkinsfile.scan` | Раннер и шаблоны systemd / Jenkins при установке без контейнера `eyes-scanner` | Bare-metal Linux / VM или Jenkins |
| `manifest-scanning.md` | Настройка источников, событий после push и восстановления | Администратор и владелец реестра |
| `INSTALL.md` / `INSTALL.html` / `HELM-VALUES.md` | Инструкция, офлайн-конфигуратор и полный справочник параметров чарта | Эксплуатация и ИБ |
| `release-native.json` / `SHA256SUMS` | Манифест сборки и контрольные суммы всех файлов комплекта | Верификация целостности до установки |
| `license.key` *(передаётся отдельно рядом с архивом)* | Подписанный ключ Ultra *(без ключа платформа работает в Community)* | Kubernetes Secret `eyes-license` или UI |

*(В стандартной JVM-поставке образы и `images.values.yaml` лежат в подкаталоге `images/`.)*

---

## 2. Архитектура, порты и профиль безопасности

```text
Браузер сотрудника ──HTTPS──▶ Ingress (TLS)
                                 │ :8080
                                 ▼
                         eyes-console (DMZ, Nginx, UID 101)
                         • отдаёт SPA и офлайн /docs.html
                         • проксирует /platform/* ──▶ eyes-platform
                         • блокирует /platform/actuator/* (404)
                                 │ :8080 (ClusterIP)
                                 ▼
                         eyes-platform (VLAN, Native, UID 10001)
                         ├──▶ PostgreSQL платформы (:5432, read/write, Flyway)
                         └──▶ Источники (только read-only: K8s API, Config Server,
                              БД сервисов, Kafka, Redis, S3, трассы, IdP/OIDC)
```

### Факты для согласования с ИБ

- **Pod Security Standards: `Restricted`** — `runAsNonRoot: true`, `UID/GID 10001` (`platform`) и `101` (`console`), `readOnlyRootFilesystem: true`, `allowPrivilegeEscalation: false`, `privileged: false`, `capabilities.drop: [ALL]`, `seccompProfile: RuntimeDefault`.
- **Distroless / закрытая сборка:** в `platform-native.oci.tar` нет оболочки (`sh`), JDK, `.class`/`.jar`, исходников, `/v3/api-docs` и lab-эндпоинтов.
- **Ноль исходящих запросов в интернет:** все ассеты и справка `/docs.html` встроены в `console.oci.tar`, лицензия проверяется локальной подписью Ed25519 без «звонков домой».
- **Минимальные права в Kubernetes:** у `eyes-console` всегда `automountServiceAccountToken: false`. У `eyes-platform` при `kubernetes.enabled: true` создаются `Role`/`RoleBinding` с `get`/`list` в перечисленных namespace и опциональным `watch` при `kubernetes.changeWatch: true` — **без прав на `Secret` и без записи**.
- **Секреты не пишутся в `values.yaml`:** `values.schema.json` отклоняет пароли и ключи в явном виде — только ссылки на существующие Kubernetes `Secret` (Vault Agent, External Secrets или `kubectl`).
- **Отказоустойчивость по умолчанию:** 2 реплики каждого компонента, `PodDisruptionBudget` (`maxUnavailable: 1`), `RollingUpdate` (`maxUnavailable: 0`), `topologySpreadConstraints`.

### Ресурсы платформы, консоли и сканера

В базовом `values.yaml` у платформы и консоли по две реплики. Для JVM (`platform.nativeImage: false`) чарт задаёт на реплику платформы **запрос памяти 1 GiB и лимит 2 GiB**. В `values-quickstart.yaml` и нативном комплекте `images.values.yaml` включён `platform.nativeImage: true`. Этот флаг меняет параметры запуска и подключение CA. Ресурсы задаются отдельно.

В таблице CPU и память указаны на один контейнер в порядке `requests` / `limits`. Мастер `INSTALL.html` задаёт ресурсы нативной платформы, консоли и размер пула. Число реплик выбирается отдельно для обоих компонентов сразу, 1 или 2. Масштаб и параметры внешней PostgreSQL приведены для планирования нагрузочной проверки.

| Профиль | `eyes-platform` (Native) | `eyes-platform` (JVM) | `eyes-console` | PostgreSQL 15+ (внешняя) | `database.maxPoolSize` на реплику |
|---|---|---|---|---|---|
| **Пилот** (до 30 сервисов, 1–3 стенда) | CPU `250m` / `1` · RAM `512Mi` / `1Gi` | CPU `500m` / `2` · RAM `1Gi` / `2Gi` | CPU `50m` / `200m` · RAM `64Mi` / `128Mi` | 1 vCPU, 2 GiB RAM, SSD от 20 GiB | `10` |
| **Стандарт** (базовые ресурсы чарта, до 120 сервисов, 10–15 стендов) | CPU `500m` / `2` · RAM `1Gi` / `2Gi` | CPU `500m` / `2` · RAM `1Gi` / `2Gi` | CPU `50m` / `500m` · RAM `64Mi` / `256Mi` | 2 vCPU, 4 GiB RAM, SSD/NVMe от 50 GiB | `10` |
| **Крупный** (120–350+ сервисов, 15–30 стендов, трассы и CI) | CPU `1` / `4` · RAM `2Gi` / `4Gi` | CPU `1` / `4` · RAM `3Gi` / `6Gi` | CPU `100m` / `500m` · RAM `128Mi` / `256Mi` | 4 vCPU, 8 GiB RAM, NVMe от 100 GiB | `15` |

Для JVM значения, отличающиеся от базовых, задайте явно в `platform.resources` с соответствующим JVM-образом. Например, для проверки профиля с запросом 1,5 GiB и лимитом 3 GiB добавьте к `helm template` и `helm upgrade` параметр `--set platform.resources.requests.memory=1536Mi,platform.resources.limits.memory=3Gi`. Сверьте итоговые `resources` в отрендеренном Deployment и в Pod после развёртывания.

- Для кучи JVM чарт задаёт `-XX:MaxRAMPercentage=70.0`. Для нативной сборки в образе указан `-XX:MaximumHeapSizePercent=70`. При `platform.nativeImage: true` чарт ограничивает молодое поколение сервера через `platform.nativeMaxYoungMiB: 64` и свободный резерв Serial GC после сборки через `platform.nativeMaxHeapFreeMiB: 32`. Меньшее молодое поколение может снизить пики RSS ценой более частых сборок. Значение `0` отключает соответствующее ограничение. Для возврата к прежнему режиму достаточно `platform.nativeMaxYoungMiB: 0`. Максимум кучи остаётся прежним. Следите за пиками памяти контейнера, временем ответа и загрузкой CPU при повторных обходах. При замерах учитывайте также потоки, TLS, сетевые буферы и `/tmp` в памяти (до `64Mi`). При настройке CA для JVM добавляется init-контейнер `truststore` с запросом `128Mi` и лимитом `256Mi`.
- Консоль использует три тома `emptyDir` в памяти для Nginx. Верхние границы составляют `32Mi` для `/var/cache/nginx`, `32Mi` для `/tmp` и `1Mi` для `/etc/nginx/conf.d`. Заполненные тома расходуют часть доступной памяти. Даже при лимите `256Mi` возможен `OOMKilled`. Проверьте пиковое потребление на своих снимках карты при нескольких одновременных запросах.
- Сканер по умолчанию выключен. При включении с `scanner.parallel: 1` контейнеры `doctor` (инициализация) и `scanner` получают каждый CPU `250m` / `2` и память `1Gi` / `1536Mi`. В лимит входит рабочий том в памяти (`scanner.scratchSize: 640Mi`). При увеличении параллелизма пересчитайте размер тома и лимит памяти по правилам чарта.
- Для PostgreSQL умножьте число одновременно работающих реплик платформы на `database.maxPoolSize` и добавьте запас для обновления, администрирования и других клиентов. Подтвердите достаточность ресурсов под фактической нагрузкой.

---

## 3. Пререквизиты (подготовить до начала деплоя)

- [ ] **PostgreSQL 15+ для платформы Eyes** — отдельная пустая база и учётная запись с правами на создание таблиц/схем (Flyway выполняет миграции при старте). БД ваших сервисов подключаются позже в UI в режиме read-only.
- [ ] **Внутренний OCI-реестр** и `imagePullSecrets` (если реестр требует авторизацию).
- [ ] **Архитектура узлов:** сверьте `platforms` из `release-native.json` с выводом `kubectl get nodes -L kubernetes.io/arch`. Для этого комплекта нужны узлы `amd64`. В смешанном кластере укажите `kubernetes.io/arch: amd64` в обоих разделах `platform.nodeSelector` и `console.nodeSelector`.
- [ ] **Инструменты на рабочей станции / бастионе:** `kubectl`, `helm` ≥ 3.12; один из `skopeo` ≥ 1.11 / `crane` / `docker` (для чтения дайджестов из зеркала или загрузки `.oci.tar`); `shasum` или `sha256sum` (при установке из архива `.tar.gz`).
- [ ] **DNS-имя, IngressClass и TLS-сертификат** (Secret в namespace установки).
- [ ] **Корпоративный корневой CA** в виде ConfigMap с `.pem`-ключами — обязателен, если PostgreSQL, Config Server, Kubernetes API, Keycloak или другие источники используют внутренний TLS.
- [ ] **Сетевые адреса для `NetworkPolicy`:** в чарте `networkPolicy.enabled: true` по умолчанию. Заранее уточните CIDR и порт PostgreSQL платформы (для `networkPolicy.platformEgress`), namespace ingress-контроллера (для `networkPolicy.consoleFrom`) и, при сегментации VLAN/DMZ, нужные `nodeSelector` и Calico `podLabels`.
- [ ] **DNS кластера *(автоматически)*:** по умолчанию `eyes-console` (`console.resolver: auto`) сам читает IP-адреса `nameserver` и суффикс `svc.<clusterDomain>` из `/etc/resolv.conf` пода на старте, а `NetworkPolicy` разрешает порт `53` в `kube-system` и NodeLocal DNSCache (`169.254.0.0/16`). Переопределять `clusterDomain`, `console.resolver` или `networkPolicy.dns` нужно только при размещении DNS в другом namespace (напр. `openshift-dns`, см. [HELM-VALUES.md](HELM-VALUES.md)).

### Сетевые доступы для выбранного исполнителя

| Откуда → куда | Что разрешить | Когда |
|---|---|---|
| Eyes → Kubernetes API | HTTPS, чтение ресурсов нужных namespace. Для подписок дополнительно `watch` | Сверка работающих версий |
| Linux / VM или агент Jenkins → Eyes | HTTPS до `/platform/api/platform/scans/worker/*` через консоль, отдельный ключ раннера | Выдача заданий и приём результатов |
| Исполнитель → реестр или Artifactory | HTTPS, только чтение нужных репозиториев и слоёв | Скачивание JAR |
| Отправитель событий → Eyes | HTTPS POST `/platform/api/platform/scans/builds` через консоль, Bearer-ключ уведомлений | Сканирование до выкладки |
| Eyes → Jenkins | HTTPS POST `<URL джобы>/buildWithParameters`, учётная запись с правами чтения и запуска одной джобы | Если выбран Jenkins |

На VM не нужен входящий порт. Раннеру не нужны Kubernetes, Docker daemon или база Eyes. Правила настраивает владелец сети, права в кластере — администратор Kubernetes, доступ к репозиториям — владелец реестра. При использовании Jenkins добавьте разрешённый адрес и порт в `networkPolicy.platformEgress`. Мастер не угадывает адреса вашей сети.

### Таблица Kubernetes Secret / ConfigMap

| Объект | Тип | Ключи | Когда нужен |
|---|---|---|---|
| `eyes-database` | `Secret` | `username`, `password` | **Обязателен до старта** (доступ к БД платформы) |
| `eyes-admin` | `Secret` | `password` | **Обязателен до старта** (пароль первичного `admin`) |
| `eyes-tls` | `Secret` (`tls`) | `tls.crt`, `tls.key` | **Обязателен**, если TLS терминируется на Ingress |
| `eyes-registry` | `Secret` (`docker-registry`) | `.dockerconfigjson` | Если внутренний реестр закрыт авторизацией |
| `corp-root-ca` | `ConfigMap` | `*.pem` | Если внутренние сервисы/БД/IdP используют внутренний CA |
| `eyes-license` | `Secret` | `license.key` | Опционально: переносимый ключ Ultra до старта (либо ввести в UI) |
| `eyes-scan` | `Secret` | `EYES_SCAN_EVENT_TOKEN` для событий и/или `EYES_SCAN_JENKINS_JOB`, `EYES_SCAN_JENKINS_USER`, `EYES_SCAN_JENKINS_TOKEN` для Jenkins | Мастер добавляет только выбранные ссылки в `platform.extraEnv`. Для VM без событий Secret не нужен |
| `eyes-oidc` | `Secret` | `client-secret` | Опционально: при включении корпоративного SSO (Keycloak / OIDC) |

---

## 4. Установка в Kubernetes + Helm (закрытый контур)

### Шаг 0. Подготовить рабочий каталог и переменные контура

Задайте переменные контура (все команды шагов 1–5 используют их без ручного редактирования):

- **Вариант А — образы уже отзеркалированы во внутренний OCI-реестр (без архива `.tar.gz`):**
  Перейдите в каталог с Helm-чартом (например, корень внутреннего Git-репозитория деплоя с `deploy/helm/eyes` или каталог с `eyes-0.2.21.tgz`). В `REGISTRY` укажите путь в зеркале до репозиториев `eyes-platform` и `eyes-console` (например, `registry-mirror.example.test/eyes`):
  ```bash
  export REGISTRY="registry-mirror.example.test/eyes"
  export NS="eyes"
  export EYES_HOST="eyes.example.test"
  export DB_SECRET="eyes-database"
  export ADMIN_SECRET="eyes-admin"
  export CHART_REF="./eyes-0.2.21.tgz"
  [ -f "$CHART_REF" ] || export CHART_REF="./deploy/helm/eyes"
  ```

- **Вариант Б — установка из офлайн-архива `eyes-0.2.21-amd64.tar.gz`:**
  ```bash
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum -c eyes-0.2.21-amd64.tar.gz.sha256
  else
    shasum -a 256 -c eyes-0.2.21-amd64.tar.gz.sha256
  fi &&
  tar -xzf eyes-0.2.21-amd64.tar.gz &&
  cd eyes-0.2.21-amd64 &&
  export REGISTRY="registry.example.test/eyes" NS="eyes" EYES_HOST="eyes.example.test" \
    DB_SECRET="eyes-database" ADMIN_SECRET="eyes-admin" CHART_REF="./eyes-0.2.21.tgz"
  ```

### Шаг 1. Подготовить образы и `images.values.yaml`

> **Важно про дайджесты:** Helm-чарт тянет образы **строго по `@sha256:...`** из `images.values.yaml`, а не по тегу.

- **Для Варианта А (образы уже в корпоративном зеркале `$REGISTRY`):** сформируйте `images.values.yaml` напрямую из фактических дайджестов в зеркале (подойдёт любой из установленных инструментов — `skopeo`, `crane` или `docker`):
  ```bash
  (
    set -e
    resolve_eyes_digest() {
      ref="$1"
      if command -v skopeo >/dev/null 2>&1; then
        digest=$(skopeo inspect --format '{{.Digest}}' "docker://${ref}") || return 1
      elif command -v crane >/dev/null 2>&1; then
        digest=$(crane digest "${ref}") || return 1
      else
        docker pull "${ref}" >/dev/null || return 1
        refs=$(docker inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "${ref}") || return 1
        digest=$(printf '%s\n' "$refs" | awk -F@ -v repo="${ref%:*}" '$1 == repo && NF == 2 {print $2; exit}') || return 1
      fi
      if [ "${#digest}" -ne 71 ] || ! printf '%s\n' "$digest" | grep -Eq '^sha256:[0-9a-f]{64}$'; then
        echo "Не удалось получить digest $ref" >&2
        return 1
      fi
      printf '%s\n' "$digest"
    }
    PLATFORM_DIGEST=$(resolve_eyes_digest "${REGISTRY}/eyes-platform:0.2.21")
    CONSOLE_DIGEST=$(resolve_eyes_digest "${REGISTRY}/eyes-console:0.2.21")
    cat > images.values.yaml <<EOF
  platform:
    nativeImage: true
    image:
      digest: "${PLATFORM_DIGEST:?}"
  console:
    image:
      digest: "${CONSOLE_DIGEST:?}"
  EOF
  )
  ```

- **Для Варианта Б (из распакованного офлайн-архива):** проверьте `SHA256SUMS` и загрузите образы с сохранением дайджестов (готовый `images.values.yaml` уже лежит в архиве):
  ```bash
  (
    set -e
    if command -v sha256sum >/dev/null 2>&1; then
      sha256sum -c SHA256SUMS
    else
      shasum -a 256 -c SHA256SUMS
    fi
    skopeo copy --preserve-digests oci-archive:platform-native.oci.tar \
      "docker://${REGISTRY}/eyes-platform:0.2.21"
    skopeo copy --preserve-digests oci-archive:console.oci.tar \
      "docker://${REGISTRY}/eyes-console:0.2.21"
    if [ -f scanner.oci.tar ]; then
      skopeo copy --preserve-digests oci-archive:scanner.oci.tar \
        "docker://${REGISTRY}/eyes-scanner:0.2.21"
    fi
  )
  ```

- [ ] Образы доступны в `$REGISTRY`, файл `images.values.yaml` содержит `sha256:...` и `nativeImage: true`.

### Шаг 2. Создать обязательные Secret (и опциональные объекты контура)

**Обязательный минимум до старта** (выполняется всегда):

```bash
namespace_yaml=$(kubectl create namespace "$NS" --dry-run=client -o yaml) &&
printf '%s\n' "$namespace_yaml" | kubectl apply -f - &&

# 1. Доступ к персональной PostgreSQL платформы Eyes
kubectl -n "$NS" create secret generic "$DB_SECRET" \
  --from-literal=username='eyes' \
  --from-literal=password='<пароль-бд-платформы>' &&

# 2. Пароль первичного администратора (обязателен до настройки SSO)
kubectl -n "$NS" create secret generic "$ADMIN_SECRET" \
  --from-literal=password='<стойкий-пароль-админа>'
```

**Опционально** (выполняйте только те пункты, которые используются в вашем контуре):

```bash
# Если передан переносимый файл license.key (в текущем или родительском каталоге)
# (ключ, привязанный к инсталляции, выпускается по ID после 1-го старта и вводится в UI):
LICENSE_PATH=./license.key; [ -f "$LICENSE_PATH" ] || LICENSE_PATH=../license.key
kubectl -n "$NS" create secret generic eyes-license \
  --from-file=license.key="$LICENSE_PATH"

# Если БД / Config Server / K8s / IdP подписаны внутренним корпоративным CA:
kubectl -n "$NS" create configmap corp-root-ca \
  --from-file=corp-ca.pem=/path/to/corp-root-ca.pem

# Если сразу подключаете корпоративный SSO (Keycloak / OIDC):
kubectl -n "$NS" create secret generic eyes-oidc \
  --from-literal=client-secret='<секрет-oidc-клиента>'
```

- [ ] Обязательные Secret созданы (или доставлены через Vault Agent / External Secrets).

Для режима «Всё на Linux / VM» передайте один случайный ключ отправителю событий и платформе через защищённое хранилище. Подготовьте файл без завершающего перевода строки. При использовании мастера выполните сгенерированную им команду создания `eyes-scan` один раз. Для ручной установки пример выглядит так.

```bash
kubectl -n "$NS" create secret generic eyes-scan \
  --from-file=EYES_SCAN_EVENT_TOKEN=/secure/eyes/EYES_SCAN_EVENT_TOKEN
```

### Шаг 3. Подготовить `eyes-site.yaml`

Для ручной установки с уведомлениями добавьте ссылку в существующий раздел `platform`. Не дублируйте этот раздел. Для Jenkins аналогично передайте три указанных выше переменных из `eyes-scan`. Поле `EYES_SCAN_JENKINS_JOB` содержит HTTPS-адрес джобы без `/buildWithParameters`.

```yaml
platform:
  extraEnv:
    - name: EYES_SCAN_EVENT_TOKEN
      valueFrom:
        secretKeyRef:
          name: eyes-scan
          key: EYES_SCAN_EVENT_TOKEN
```

Скопируйте [values-quickstart.yaml](values-quickstart.yaml) в `eyes-site.yaml` (или скачайте готовый файл из [INSTALL.html](INSTALL.html)) и заполните параметры контура:

- `image.registry` (и `image.pullSecrets`, если нужен)
- `database.url` (без пароля в URL!) и `database.secret`
- `ingress.className`, `ingress.hosts`, `ingress.tls`
- `networkPolicy.platformEgress` (CIDR и порт PostgreSQL платформы) и `networkPolicy.consoleFrom`
- **При сегментации VLAN/DMZ и Calico:** задайте `platform.nodeSelector` / `console.nodeSelector` и `platform.podLabels`
- **При внутреннем CA:** добавьте `trust: { configMap: corp-root-ca }` *(не отключайте `platform.nativeImage: true` — в нативном образе сертификаты монтируются напрямую в `/etc/eyes/ca` без `keytool`)*
- **При подключении ключа через Secret:** добавьте `license: { secret: { name: eyes-license, key: license.key } }`
- **При чтении локального кластера без ручного `kubeconfig`:**
  ```yaml
  kubernetes:
    enabled: true
    changeWatch: true  # опционально, требует watch
    stands:
      pilot: [apps-pilot]
    calico: true
  ```

- [ ] `eyes-site.yaml` сохранён в каталоге комплекта.

### Шаг 4. Согласовать RBAC с ИБ и установить чарт

Для коннектора из консоли можно подготовить отдельную учётную запись в читаемом кластере. Для релиза `eyes` следующий пример создаёт `eyes-reader` в namespace установки и даёт доступ к двум namespace стенда. В настройках коннектора укажите `test7=shop-test7+ledger-test7`. Личные учётные данные оператора для чтения стенда не нужны.

```yaml
kubernetes:
  enabled: false
  calico: true
rbac:
  create: true
  readerNamespaces: [shop-test7, ledger-test7]
  clusterRole: false
```

Проверьте результат через `helm template` ниже. Права на Secret, ConfigMap и изменение ресурсов отсутствуют. Если требуются глобальные политики Calico, согласуйте отдельно `rbac.clusterRole: true`. Для удалённого кластера передайте администраторам этого кластера только проверенный вывод `templates/rbac.yaml`. Namespace учётной записи должен существовать. Для доступа используйте выданный по регламенту kubeconfig с ротацией токена. Не добавляйте токен в values.

В `INSTALL.html` укажите фактический namespace HAProxy или видимые адреса источников в CIDR. Для коннекторов из консоли внесите в дополнительные исходящие подключения пары CIDR и TCP-порта для API Kubernetes, каждого адреса Config Server и внешних баз данных. Проверяйте адрес после трансляции в вашем CNI. Для прямой сверки ревизии пода нужен также доступ от Eyes к порту управления пода и разрешение входящего трафика у получателя. При закрытом порте данные ветки помечаются как неподтверждённые. Для строгой проверки укажите `settings.requirePodRevision: true` в Helm или `SETTINGS_REQUIRE_POD_REVISION=true` в окружении платформы.

Если отдельный читатель не нужен, при подключении из консоли переходите к сухой проверке ниже. Команда ниже формирует права для отдельного читателя или для встроенного источника при `kubernetes.enabled: true` и `rbac.create: true`, если заданы namespace для чтения. Они должны существовать до установки. При включённых дополнительных правах Calico проверьте также ClusterRole и ClusterRoleBinding в выгрузке.

```bash
helm template eyes "$CHART_REF" -n "$NS" \
  -f eyes-site.yaml -f images.values.yaml \
  --show-only templates/rbac.yaml > eyes-rbac-for-sec.yaml
```

Если в БД уже есть данные Eyes, до установки сверьте [порядок обновления](#обновление-и-откат). При первом переходе через V75, V82, V87–V91 или V93 потребуется остановить старые реплики.

```bash
# Сухая проверка схемы values.schema.json и манифестов
helm template eyes "$CHART_REF" -n "$NS" \
  -f eyes-site.yaml -f images.values.yaml > /dev/null &&

# Установка (images.values.yaml последним — дайджесты и nativeImage: true всегда имеют приоритет)
helm upgrade --install eyes "$CHART_REF" \
  --namespace "$NS" --create-namespace \
  -f eyes-site.yaml -f images.values.yaml --wait
```

- [ ] `helm upgrade --install` завершился без ошибок.

### Шаг 5. Проверить готовность

```bash
kubectl -n "$NS" rollout status deploy/eyes-platform deploy/eyes-console

# 1. API входа отвечает 200 (requireAuthentication: true)
curl -fsS "https://${EYES_HOST}/platform/api/platform/auth/me"

# 2. Встроенная офлайн-справка доступна (200)
curl -fsSI "https://${EYES_HOST}/docs.html" | head -n 1

# 3. Actuator закрыт снаружи (ожидается 404)
curl -s -o /dev/null -w '%{http_code}\n' "https://${EYES_HOST}/platform/actuator/health"
```

- [ ] Оба Deployment готовы, `/auth/me` и `/docs.html` возвращают `200`, `/platform/actuator/health` возвращает `404`. Для первичного входа по паролю проверьте `signInAvailable: true` в ответе `/auth/me`, затем войдите в консоль и откройте «Подключения». Если вход выключен, сверьте `auth.localAdminEnabled`, `auth.requireAuthentication` и Secret администратора с `values-quickstart.yaml`.

---

## 5. Вариант для быстрого пилота (Docker Compose)

До запуска экспортируйте из менеджера секретов переменные для выбранных сценариев из таблицы `eyes-scan`. Новый `compose.yaml` передаст их бэкенду. При работе на отдельной VM настройте доступный ей HTTPS-адрес Eyes. Для пилота на одной машине можно использовать `http://127.0.0.1:8090/platform`. Удалённые клиенты не могут использовать loopback другого хоста.

Проверьте `docker compose version` и `docker compose up --help`. Нужны Compose с поддержкой `depends_on.restart`, `--wait` и `--wait-timeout`, а также `openssl` и `curl`. Если работаете на другом компьютере, откройте консоль через туннель к порту на хосте Docker. По умолчанию порт доступен только на этом хосте.

На одной ВМ запустятся PostgreSQL, `eyes-platform` и `eyes-console`. Для этого шага Kubernetes не требуется.

**Вариант А — образы доступны из корпоративного зеркала реестра (без архива `.tar.gz`):**
Скопируйте `deploy/quickstart/compose.yaml` в рабочий каталог (в качестве `compose.yaml`) и задайте префикс зеркала:

```bash
PLATFORM_IMG="registry-mirror.example.test/eyes/eyes-platform:0.2.21"
CONSOLE_IMG="registry-mirror.example.test/eyes/eyes-console:0.2.21"
docker pull "$PLATFORM_IMG" &&
docker pull "$CONSOLE_IMG"
```

**Вариант Б — установка из офлайн-архива `eyes-0.2.21-amd64.tar.gz`:**

```bash
verify_eyes_checksum() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum -c "$1"
  else
    shasum -a 256 -c "$1"
  fi
}
verify_eyes_checksum eyes-0.2.21-amd64.tar.gz.sha256 &&
tar -xzf eyes-0.2.21-amd64.tar.gz &&
cd eyes-0.2.21-amd64 &&
verify_eyes_checksum SHA256SUMS &&
platform_load=$(docker load -i platform-native.oci.tar) &&
docker tag "${platform_load##* }" eyes-platform:0.2.21 &&
console_load=$(docker load -i console.oci.tar) &&
docker tag "${console_load##* }" eyes-console:0.2.21 &&
PLATFORM_IMG="eyes-platform:0.2.21" &&
CONSOLE_IMG="eyes-console:0.2.21"
```

Для первого запуска сохраните `EYES_ADMIN_PASSWORD` и `EYES_DB_PASSWORD` в файле `.env` рядом с `compose.yaml`. Команда ниже создаёт его с двумя случайными паролями и закрытыми правами. Если файл уже есть, используйте сохранённые значения. Docker и приложение используют пароль БД при первом создании тома. Сохраните файл для следующих запусков.

```bash
(
  set -eC
  umask 077
  admin_pw=$(openssl rand -hex 24)
  db_pw=$(openssl rand -hex 24)
  {
    printf 'EYES_ADMIN_PASSWORD=%s\nEYES_DB_PASSWORD=%s\n' "$admin_pw" "$db_pw"
    printf 'EYES_PLATFORM_IMAGE=%s\nEYES_CONSOLE_IMAGE=%s\n' "${PLATFORM_IMG:-eyes-platform:0.2.21}" "${CONSOLE_IMG:-eyes-console:0.2.21}"
  } > .env
)
```

При обновлении с существующим томом PostgreSQL сначала сверьте [порядок обновления](#обновление-и-откат).

Запустите из того же каталога. Если вы используете свой образ PostgreSQL, порт или адрес привязки, сохраните значения `EYES_POSTGRES_IMAGE`, `EYES_PORT` и `EYES_BIND` в том же файле. Для Ultra предварительно экспортируйте `LICENSE_KEY` из менеджера секретов.

```bash
docker compose --env-file .env -f compose.yaml up -d --wait --wait-timeout 180
```

В изолированном контуре без доступа к Docker Hub укажите в `EYES_POSTGRES_IMAGE` адрес образа PostgreSQL 15+ из корпоративного реестра (или предварительно загруженного `docker load`). По умолчанию консоль слушает только `127.0.0.1:8090` (для доступа с других хостов задайте `EYES_BIND=0.0.0.0`). Дождитесь ответа API и откройте [локальную консоль](http://127.0.0.1:8090). Имя для входа — `admin`, пароль хранится в `EYES_ADMIN_PASSWORD` в вашем `.env`. Пустой список подключений при первом входе ожидаем.

```bash
curl --retry 30 --retry-connrefused --retry-delay 2 -fsS http://127.0.0.1:8090/platform/api/platform/auth/me
```

При запуске с `--wait` Compose проверяет готовность платформы с её базой PostgreSQL и доступность API входа через консоль. Отдельный запрос `auth/me` показывает, разрешён ли вход. База при этом может быть недоступна.

Для старого Compose без `--wait` запустите `docker compose --env-file .env -f compose.yaml up -d`. Проверьте, что в ответе `auth/me` поле `signInAvailable` равно `true`. Убедитесь, что внутренняя проверка готовности вернула `UP`. После обновления только платформы повторите обе проверки.

```bash
docker compose --env-file .env -f compose.yaml exec -T console \
  wget -T 3 -qO- http://platform:8080/actuator/health/readiness
```

Если PostgreSQL недоступна, проверка готовности может завершиться по тайм-ауту. После восстановления БД платформа снова принимает запросы без перезапуска. Отказ подключённого источника стенда проверяйте в разделе «Подключения».

Если Compose просит `EYES_ADMIN_PASSWORD` или `EYES_DB_PASSWORD`, убедитесь, что рядом с `compose.yaml` лежит нужный `.env` с непустыми значениями. При повторном запуске используйте сохранённый пароль базы.

Если время ожидания вышло или API продолжает возвращать 502, выполните `docker compose ps -a` и `docker compose logs --tail=80 platform postgres console`. Проверьте запуск PostgreSQL, пароль ранее созданной БД и доступность образов для архитектуры хоста.

---

## 6. Первые шаги после открытия консоли

1. **Войти администратором** (`admin` + пароль из `eyes-admin` / `EYES_ADMIN_PASSWORD`).
2. **Подключить источники данных** (**Подключения → Источники → Добавить подключение**):
   - Для обнаружения запущенных версий подключите **Kubernetes** (адрес API и ServiceAccount-токен либо импорт `kubeconfig`). Выполните проверку, сохраните подключение и дождитесь первого успешного чтения. Убедитесь, что нужные namespace и сервисы появились на стенде. Для двух стендов в одном кластере укажите отдельное соответствие `стенд=namespace` на каждой строке. Для разных кластеров сохраните два подключения, у каждого свой адрес, CA, токен и соответствие. Адрес должен открываться из контейнера платформы. Для сверки выберите стенд в консоли и сравните имена и число готовых реплик с `kubectl -n <namespace> get deployments`. Состояние `WAITING` возможно до первого чтения; при ошибке посмотрите время последнего успешного чтения и сообщение источника.
     У токена, выпущенного через `kubectl create token`, есть срок действия. Перед его окончанием выпустите новый токен для того же ServiceAccount, обновите учётные данные сохранённого подключения и проверьте время следующего успешного чтения. При 401 проверьте токен, при 403 — роль и её привязку в выбранном namespace.
   - При необходимости добавьте **Config Server**, **БД сервисов** (PostgreSQL / Oracle / MySQL / SQL Server / ClickHouse / MongoDB / OpenSearch), **Kafka**, **Redis**, **S3/MinIO**. Пароли и CA шифруются AES-256-GCM в БД платформы (либо передаются ссылками `env:` / `file:`).
   - **Автосканирование JVM.** Откройте «Автосканирование → Настроить». Нажмите «Загрузить план» и выберите `eyes-scan-plan.json` или заполните поля вручную. Загрузка меняет только два режима и общий лимит потоков в форме. Ключи, фильтры и параметры повторов сохраняются. До нажатия «Сохранить» режимы не применяются.
   - **Прямая публикация из CI/CD** остаётся отдельным вариантом для тех, у кого сканер запускается в пайплайне (а также для не-JVM стеков: Go, .NET, Python, TypeScript). Для режима «Всё на Linux / VM» для JVM этот шаг можно пропустить.
     1. **Где взять сканер:**
        - **Через OCI-образ `<registry>/eyes-scanner:0.2.21`** *(рекомендуется при доставке через зеркало реестра — ничего ставить на агент не нужно; внутри `jvm`, `go`, `dotnet`, `python` и подхват CA из `/etc/eyes/ca`)*;
        - **Либо из распакованного каталога `readers/`** в базовом образе CI-раннера / Nexus raw-репозитории (`eyes-reader-jvm`, `eyes-reader-go`, `eyes-reader-dotnet` статические; `eyes-reader-python.pyz` — Python 3.9+; `eyes-reader-typescript.tar.gz` — Node 22+ без `npm install`).
     2. **Разделите доступ к проверке и публикации.** Для публикации откройте **Подключения → Источники → Манифесты из CI/CD**, выпустите Bearer-токен и сохраните его в секретах задания публикации как `EYES_TOKEN`.

        Для `check` на закрытой установке обновите платформу, сканеры и шаблон CI вместе. В менеджере секретов создайте отдельное случайное значение из 32–256 символов `A-Z`, `a-z`, `0-9`, `_`, `-`, без префиксов `eyes_pub_` и `eyes_scan_`. Не используйте токены публикации, раннера или уведомлений. Задайте ссылку на Secret в `manifests.checkTokenSecret` чарта или передайте `REGISTRY_CHECK_TOKEN` всем репликам платформы. Пустой Secret блокирует запуск. При изменении ключа перезапустите все реплики и обновите переменную CI. На время ротации приостановите проверки, пока все реплики не получат новое значение.

        Передайте тот же ключ в защищённой маскируемой переменной `EYES_CHECK_TOKEN` только доверенному заданию `check`. Закрепите HTTPS-адрес в защищённой `EYES_PLATFORM_URL`. Используйте готовый манифест из задания `scan` без секретов. Отчёт сравнения может раскрывать сведения о зависимостях **любого стенда этой установки**. Выдавайте ключ только тем, кому разрешены эти сведения. Не передавайте его коду из непроверенных веток. Сканер не подставляет `EYES_TOKEN` вместо отсутствующего ключа. При настройке `REGISTRY_CHECK_TOKEN` анонимная проверка и запись в реестр закрываются и в лабораторном режиме.

        Пример для доверенного задания с установленным CLI и переменными из CI

        ```bash
        eyes-reader-go check --manifest manifest.json --platform "$EYES_PLATFORM_URL" --environment "$EYES_ENVIRONMENT"
        ```

        Ожидайте `stored=false` и логическое поле `breaking` в ответе текущей платформы. При обычных настройках код возврата 1 означает несовместимое изменение, 2 означает ошибку проверки.

     3. **Как вызывать в пайплайне:**
        - **Контейнером `eyes-scanner:0.2.21` (JVM / Go / .NET / Python):**
          ```bash
          docker run --rm --user "$(id -u):$(id -g)" --read-only --tmpfs /tmp:size=256m,mode=1777 \
            -v "$PWD:/work:ro" \
            -v /path/to/corp-ca:/etc/eyes/ca:ro \
            -e EYES_TOKEN \
            registry-mirror.example.test/eyes/eyes-scanner:0.2.21 \
            publish --input /work/<build/libs/app.jar|bin/Release/App.dll|.> \
              --service <name> --version <ver> --platform https://<host>/platform --environment <stand>
          ```
          *(Для build-джобы JVM без привязки к стенду: замените `publish ...` на `publish-build --jar /work/build/libs/app.jar --platform https://<host>/platform --image <image> --digest sha256:...`.)*
        - **Локальным бинарником из `readers/` (включая TypeScript на агенте с Node 22+):**
          `EYES_TOKEN="$EYES_TOKEN" ./readers/eyes-scanner publish --input <app.jar|App.dll|.> --service <name> --version <ver> --platform https://<host>/platform --environment <stand>`

        При очистке каталога верните в `POST /api/platform/registry/builds/prune` только значения `candidates[].id` из свежего `GET /api/platform/registry/builds/prunable` после подтверждения отсутствия соответствующего артефакта. Это идентификаторы конкретных версий кандидатов. Идентификатор сборки из ответа на загрузку или устаревший список дадут `skipped`. После повторной публикации получите новый список и проверьте артефакты заново. На время обновления реплик приостановите задачи очистки. Без `artifactUrl` сборка не попадает в список автоматической очистки.

        Один вызов проверяет до `limit` записей (по умолчанию 500, максимум 2000). Если получен `nextCursor`, передайте его в параметре `after` следующего GET или в `prune-snapshots --after` с теми же настройками возраста и режима проверки. Значение `null` означает конец выборки. Отсутствие поля у старой платформы не подтверждает полноту проверки. Каждый новый цикл начинайте без курсора, чтобы повторно проверить сохранившиеся и обновлённые артефакты.

        При ошибке проверки хотя бы одного артефакта `prune-snapshots` возвращает код `2`, в том числе с `--dry-run true`. Команда сохраняет непроверенные записи. Если часть артефактов подтверждённо отсутствует (HTTP 404 или 410), в обычном режиме их записи уже могут быть удалены. После восстановления доступа повторите проверку с начала. Пропуск изменившейся записи сервером (`skipped`) сам по себе ошибкой проверки не считается.

        При интеграции напрямую с HTTP API укажите `dryRun=false` в запросе публикации. По умолчанию API выполняет проверку. В обоих случаях возможен HTTP 200. Перед публикацией в конкретный стенд сверьте digest артефакта с образом готового pod. При расхождении сохраните манифест как артефакт CI и пропустите запись в этот стенд. В поставке 0.2.11 позднее событие предыдущего релиза может вернуть в реестр стенда старую версию даже после отката приложения. После публикации и после отката проверьте имя, версию и digest в реестре Eyes. Если старое задание уже записало свой результат, повторно опубликуйте манифест действующей сборки и проверьте его чтением из того же стенда.
        Для TypeScript запускайте сканер в рабочем каталоге сборки, где установлены зависимости сервиса по его lock-файлу. Комплект содержит зависимости самого сканера. Если в результате `uses: []`, проверьте наличие зависимостей проекта и повторите чтение до публикации.
        *(Готовые обёртки для Jenkins / GitLab CI лежат в `readers/ci/eyes-reader-job.py` и `readers/ci/eyes-reader.gitlab.yml`; примеры — в консоли на вкладке **Слои и доступы**.)*
   - **Трассы (Jaeger / Tempo / Elastic APM)** и метрики **Istio** включаются в `eyes-site.yaml` (блоки `traces.*` и `traffic.*` в [HELM-VALUES.md](HELM-VALUES.md)).
   - **RabbitMQ** публикует метаданные через Management API. Задайте `RABBITMQ_CATALOGS` в окружении платформы для конкретного стенда и vhost. Если оба стенда читают один vhost с одинаковыми правами, они увидят общий список очередей. Для проверки доставки проведите сообщение с известным ID от производителя к потребителю.
3. **Проверить / активировать лицензию Ultra** (**Настройки → Лицензия**):
   - Без ключа работает редакция **Community** (до 10 уникальных сервисов, до 2 стендов; один и тот же сервис на нескольких стендах учитывается как 1 уникальный сервис).
   - Для выпуска ключа, привязанного к инсталляции, скопируйте `ID инсталляции` и вставьте полученный `license.key` в UI или смонтируйте через `license.secret`.
   - **Приоритет источников ключа:** БД (введён в UI) → `LICENSE_KEY` → Helm Secret (`LICENSE_FILE`) → Community. Если ключ введён в UI, последующее обновление Helm Secret не перекроет его, пока ключ в UI не обновят или не удалят.
4. **Подключить корпоративный SSO (Keycloak / OIDC — доступно в Ultra):**
   - Подключается существующий корпоративный IdP заказчика (свой Keycloak Eyes не поднимает).
   - Откройте **Настройки → Вход и SSO**, скопируйте `Callback URI`, `Post-logout URI` и `Backchannel Logout URL` в confidential OIDC-клиент (Standard flow + PKCE S256), заполните `auth.oidc` в `eyes-site.yaml` и примените `helm upgrade`. Для аварийного доступа оставьте `auth.localAdminEnabled: true`.

---

### Как подключить существующий Argo CD

После создания стендов откройте «Подключения → Источники → Добавить подключение → Argo CD». Укажите адрес HTTPS, токен для чтения и при необходимости сертификат CA. Нажмите «Проверить черновик» и привяжите каждое назначение к своему стенду. Для Strimzi включите сверку KafkaConnector. Сохраните подключение и откройте «Карта → Сеть → Argo CD». Сверьте приложение, namespace и историю на каждом стенде. Подробности и диагностика приведены в [инструкции Argo CD](argocd-inventory.md).

### Как проверить первые данные на двух стендах

Пример для двух namespace в одном кластере. В поле соответствия стендов и namespace укажите две строки. Вместо примера подставьте имена своих стендов слева и реальные namespace справа.

```text
qa-east=pilot-blue
qa-west=pilot-green
```

Если подключения раздельные, оставьте на каждом только относящуюся к нему строку. Для новых стендов не ограничивайте подключение существующим `default`. После сохранения соответствий Eyes добавит оба имени в список стендов. Пустой служебный `default` исчезнет. Если он указан явно или в него уже пришли данные, он останется. Для подключения БД и брокеров выберите соответствующий стенд. Проверьте, что сервис, присутствующий только в одном namespace, не попал в соседний.

**Как разделить базы общего сервера PostgreSQL**

В **Подключения → PostgreSQL → Редактировать → Дополнительные настройки → Базы данных / правила по стендам** проверьте фильтр. Для подключений из консоли в режиме **Все стенды** или при явном выборе нескольких стендов пустое поле включает автоматический отбор по суффиксу `*_{stand_}`. Стенд `test7` получит `orders_test7`, но не `orders_test8`, `orders_test70` или `orders`. Для `qa-east` суффикс равен `_qa_east`. Режим **Все стенды** сохраняет фильтр, даже если остался один стенд. Явный выбор одного стенда с пустым полем предназначен для выделенного сервера и открывает чтение всего доступного каталога.

Если у баз свои имена, задайте явные правила. Например, первая строка назначает две базы без суффиксов, вторая обслуживает остальные стенды.

```text
test1=orders,ledger
*=*_{stand_}
```

Если все базы без суффикса принадлежат первому стенду, нажмите **test1 без суффикса**. Кнопка доступна при пустом поле и единственном подходящем первом стенде. Проверьте предложенные правила перед сохранением.

```text
test1=*,!*_test*
*=*_{stand_}
```

У `test1` останется `name_db`, у `test2` будет `name_db_test2`. Исключение отсекает имена с `_test` в любом месте, в том числе базы стендов, которых сейчас нет в Eyes. Если есть посторонние базы без суффикса или `_test` входит в само имя приложения, используйте точный список для первого стенда.

Уточните правила при неоднозначных именах, например `qa-east` и `qa_east`. При отсутствии совпадений Eyes не переходит к чтению всех баз. Автоматическая маска используется только для наблюдения. Для операций репликации требуется явная область подключения и действующие разрешения.

Отбор происходит до лимита в 80 баз за одно чтение стенда. Индикатор «80 из 720» означает, что фильтру соответствуют 720 доступных баз. В выборку попали первые 80 по имени. При необходимости сузьте маску, сохраните подключение и обновите чтение. Для подтверждения источника подписки нужны слоты и публикации из полного каталога. Проверьте время нового снимка в **Подключениях** и затем откройте **Репликацию**.

**Имена без суффикса на первом стенде**

В **Подключениях** выберите правило отдельно для каждого источника. ID стенда сохраняется во всех случаях. Для Kubernetes можно явно сопоставить `test1=app+app-waves` и `test2=app-test2+app-waves-test2`. Если профиль Config Server отличается от ID, задайте его явно.

* Для PostgreSQL используйте правила выше. На общем сервере проверьте, кому принадлежат базы без суффикса.
* Для Kafka с именами `orders`, `orders.test2`, `orders.test7` выберите `.{stand:1}` в настройках брокера. В Helm этому соответствует поле `brokers.kafka[].topicSuffix`. Доступны также `_{stand:1}`, `-{stand:1}` и `{stand:1}`. Выберите только одну группу стендов, например test1–test12. Указанный разделитель должен совпадать с фактическим. Имена без номера относятся к первому стенду. Топики с продолжением после номера, например `orders.test7.DLT`, при таком отборе пропускаются. Для групп остаётся лимит 150 на чтение, о неполной выборке сообщает статус каталога. Без подключения Kafka платформа читает конкретное имя из конфигурации приложения и сохраняет пустой `topic-postfix`.
* Для Redis на одном сервере, если номера стоят в конце ключа, задайте общий префикс, например `*/orders=orders:`, и включите режим парных ключей. Сначала проверьте [примеры и ограничения Redis](redis-catalog.md). Для раздельных префиксов можно оставить этот режим выключенным и указать две строки — `test1/orders=orders:` и `*/orders=orders_{stand}:`. При пустых правилах SCAN выключен.

**Как добавить стенд и сохранить текущую карту**

Допишите новую строку к существующим соответствиям. Слева от `=` стоит постоянный ID стенда. Например, к `test=shop+ledger` можно добавить `test2=shop-test2+ledger-test2`. Замена `test` на `test1` создаст отдельный стенд с собственной историей, даже если справа остались те же namespace.

Для Config Server и PostgreSQL проверьте выбор стендов, профили и маски баз. Eyes сохраняет снимки там, где условия чтения остались прежними. Если для исходного стенда выбраны все базы, а для остальных задан шаблон `*_{stand}`, новый стенд меняет список исключений исходного. Тогда Eyes перечитает и его каталог. Проверка доступности вручную остаётся отдельным действием.

В режиме **Все стенды** новые подходящие стенды подключаются автоматически. Режим **Выбрать стенды** ограничивает подключение отмеченными ID. В таблице Kubernetes крестик убирает привязку только из черновика. До сохранения её можно вернуть.

После сохранения дождитесь автоматического чтения. Сначала Eyes получает список подов нового стенда, затем читает конфигурацию сервисов. В событийном режиме готовые части долгого чтения попадают на карту по мере обработки. Если нужен принудительный запуск, откройте **Подключения → Источники**, выберите подключение и нажмите **Обновить** для текущего стенда, **Выбрать стенды** для группы или **Обновить все** для всех стендов этого подключения. Полное обновление Config Server повторно запрашивает настройки сервисов на выбранных стендах.

При задержках сравните время ожидания в очереди (`eyes.source.wait`), длительность чтения (`eyes.source.read`) и сборки карты (`eyes.stand.build`). В сводке `eyes.diagnostic` ищите вид источника. Успешные чтения от 10 секунд учитываются в `SLOW_SUCCESS`. Ожидания от 15 секунд и превышения срока остаются отдельными записями. Конкретный стенд и источник сверяйте по метрикам и списку источников. Ответ HTTP 202 подтверждает приём запроса в очередь.

Сверьте исходные данные для каждого namespace. Для разных кластеров передайте свой `--context` каждой команде.

```bash
kubectl -n pilot-blue get deploy
kubectl -n pilot-green get deploy
kubectl -n pilot-blue get pods -o custom-columns='POD:.metadata.name,READY:.status.containerStatuses[*].ready,IMAGE_ID:.status.containerStatuses[*].imageID'
kubectl -n pilot-green get pods -o custom-columns='POD:.metadata.name,READY:.status.containerStatuses[*].ready,IMAGE_ID:.status.containerStatuses[*].imageID'
```

1. Откройте **Карту** поочерёдно на каждом стенде. Сверьте одноимённый сервис с его Deployment по имени, образу и числу реплик. Во время выката проверьте также imageID работающих pod.
2. Опубликуйте манифест реального артефакта на явно указанном стенде или дождитесь привязки по digest из каталога сборок. Убедитесь, что у сервиса появилась ожидаемая версия. При проверке кандидата в режиме dry-run текущая версия должна сохраниться.
   Перед сравнением дождитесь первого успешного чтения настроек после публикации. Если карта пока не находит адрес БД, проверьте время чтения настроек и наличие нужной переменной в pod. Обновите карту после следующего чтения. Если адрес всё ещё отсутствует, сверьте имя переменной в манифесте и её значение в окружении. Для проверки трасс проведите операцию с известным ID и дождитесь передачи всех её частей в хранилище. Первый ответ может содержать только начало цепочки.

   Откройте **Стенды и версии → Только расхождения**. Проверьте отсутствующие сервисы, отличия образов при одинаковой версии и состояние приложения. Задачи Kubernetes без привязки к сервису видны на карте отдельно. Они не должны занимать строки в матрице сервисов. При замене образа без обновления метки версии приоритет имеет манифест с подтверждённым digest. История публикаций может содержать более новую сборку. При потере связи смотрите статус источника и время чтения. Последний известный образ не подтверждает, что приложение сейчас работает.
3. Проведите запрос через приложение. Для HTTP и gRPC сохраните ID трассы, для Kafka и MQ — ID бизнес-операции и результат обработки. В Eyes откройте карту и источник сведений о связи. Если это сведения из сборки, проверьте настройку и время последнего чтения трасс.
4. Для проверки PostgreSQL подключите БД издателя и подписчика и сверьте имена публикации, слота и подписки с администраторами БД. При нескольких подключениях к одному серверу учитывайте область каждого подключения. Один слот может появиться в нескольких чтениях.
5. Если выбрана установка Compose, задайте параметры Jaeger через дополнительный файл `compose.traces.yaml`. Адрес в `JAEGER_URL` должен открываться **из контейнера platform**. Передайте те же параметры запуска, включая образы, что в § 5, и добавьте второй файл: `docker compose -f compose.yaml -f compose.traces.yaml up -d`. После пересоздания контейнера проверьте подключение и откройте известную трассу в нужном стенде.

   ```yaml
   services:
     platform:
       environment:
         TRACES_ENABLED: "true"
         TRACES_PROVIDER: jaeger
         JAEGER_URL: https://jaeger.example.test
   ```

### Как проверить первый сбор

Откройте **Настройки → Автосканирование**. Вверху панели виден выбранный стенд, под ним настройки исполнителей для всей установки. Переход на другой стенд меняет счётчики. Для просмотра хода работы сохранять настройки не требуется.

1. Дождитесь первого полного чтения Kubernetes. Пока данных нет, проверьте доступ и список пространств имён в подключении. Готовность веб-страницы и готовность инвентаризации проверяются отдельно.
2. При включённом сборе незавершённый прогресс виден в шапке текущей карты. Нажмите на индикатор, чтобы открыть подробности. В дроби считаются сервисы, а в строке «Сборки» — разные запущенные версии. Во время выката один сервис может ожидать сразу два манифеста.
3. Откройте список сервисов. Сверьте digest с imageID готового пода. Если чтение прервано, дождитесь новой успешной проверки перед выводом об удалении сервиса.
4. После получения манифестов откройте карту, выберите связь и проверьте источник данных. Манифест может описывать вызов, по которому за выбранный период не было трасс. Состояние доступности в этом случае может оставаться неизвестным.
5. Для сравнения откройте **Историю** на карте и выберите моменты до выкладки и после. В **Сравнении стендов** включите **Только расхождения** для проверки версий. Для одноимённых топиков на разных брокерах сохраните отдельную закладку каждой связи. Если у старой закладки не определён канал, проверьте брокер в карточке связи.

### 6.1. Eyes Scanner в Kubernetes или на VM

Для сканера в Helm с шаблоном `templates/runner-token.yaml` начните с
[подготовки ключа внутри кластера](manifest-scanning.md#запуск-через-helm-без-ручного-списка-сервисов).
После включения `scanner.autoGenerateToken` и `scanner.enabled` убедитесь, что в интерфейсе показано
«Ключ задан при установке». В этом режиме пропустите шаг 2 ниже. Для первого запуска ограничьте сбор
одним стендом и сервисом, а события после push подключите позже.

1. В блоке «Автосканирование» для стендов выберите «Eyes Scanner». Для проверки оставьте события после push выключенными и задайте один поток. В `platform` выберите обнаруженный реестр для проверяемой сборки и нажмите «Применить».
2. Выпустите ключ раннера. Передайте его исполнителю защищённым способом. Запустите контейнер `eyes-scanner` из той же поставки с командой `listen` (на ВМ с Docker или в Kubernetes `Deployment`) либо установите bare-metal службу systemd по [инструкции раннера](manifest-scanning.md#подготовка-исполнителя). В этом режиме не нужны джоба и токен Jenkins.
3. Сохраните настройки. Убедитесь, что раннер подключился (`docker logs eyes-runner` / `kubectl logs deploy/eyes-runner` либо `sudo journalctl -u eyes-runner -n 30`; для bare-metal systemd при включённой очистке проверьте также `systemctl list-timers eyes-cleanup.timer`). При первом чтении Eyes сопоставит запущенные версии с каталогом и поставит пропуски в очередь. Прогресс относится к выбранному стенду.
4. Один раз настройте [отправку события после push](manifest-scanning.md#новые-сборки-без-jenkins). Подойдут уведомитель реестра или адаптер, который преобразует его формат в JSON Eyes. Для доступа напрямую к бэкенду путь начинается с `/api/platform/`, через консоль — с `/platform/api/platform/`. Используйте отдельный ключ `EYES_SCAN_EVENT_TOKEN`. Ключ раннера не даёт права отправлять уведомления.
5. Для проверки опубликуйте тестовый образ и повторите то же событие. Должна появиться одна запись со статусом «Готово». До выкладки версия стенда не изменится. После выкладки проверьте digest и прогресс. При пропуске уведомления версия будет найдена через Kubernetes.
6. Если сервис удалили или выключили, он уйдёт из активного счётчика после полного актуального чтения. Во время смешанного rollout для готовности нужны манифесты всех работающих версий. Откат к известной версии использует каталог.

### 6.2. Как поменять исполнителя после установки

1. Подготовьте новую VM или [джобу Jenkins](manifest-scanning.md#jenkins). При первом подключении Jenkins разрешите исходящий HTTPS и задайте переменные на бэкенде. Изменения переменных окружения требуют обновления Deployment или пересоздания контейнера платформы. Переустанавливать Eyes и заново выкладывать сервисы не нужно.
2. В «Настройки → Автосканирование» или «Подключения → Источники → Автосканирование → Настроить» измените один или оба сценария и сохраните. Новый исполнитель получает следующие задания. Принятые задания могут завершиться на прежнем исполнителе. Готовые манифесты сохраняются.
3. После завершения работ отключите старую службу или джобу. При окончательном переходе смените общий ключ и обновите его у всех оставшихся исполнителей. Отзыв старого ключа сразу возвращает принятые задания в очередь. Если раньше сборка сама отправляла манифесты, отдельно отключите этот шаг или отзовите соответствующий токен. Переключатель не меняет чужие пайплайны.

## 7. Обновление, продление лицензии и диагностика

Для одной реплики с `platform.updateStrategy: Recreate` или `Auto` новый чарт и поддерживающий образ выполняют миграции при старте. Сохраните `platform.replicas: 1`, оставьте значения по умолчанию для `upgradeMode` и `migrationJob`. В опубликованной 0.2.18 запуск через V82 или V93 ещё требует отдельного шага. См. [обновление Helm](HELM-VALUES.md#обновление).

Перед обновлением проверьте восстановление снимка БД. Приостановите выдачу заданий и запись извне, дождитесь завершения работы. Нужна выделенная БД с одним владельцем развёртывания, правами на DDL и прямым либо сеансовым подключением. При обновлении старый под остановит Kubernetes. Перед V82 или V93 платформа проверит отсутствие чужих сессий и действующих заданий. После обычного обновления Helm или Sync проверьте готовность API, историю Flyway и очередь. Пропустите ручной запуск Job.

Для ранее настроенного ArgoSync с одной репликой доступен режим одного полного Sync. См. раздел «ArgoSync» в [справочнике Helm](HELM-VALUES.md#argosync).
Сначала проверьте резервирование, режим соединения PostgreSQL и права в namespace. При выбранном
`platform.upgradeMode: ArgoSync` переключениями реплик и миграцией управляют волны Argo CD. В выпущенном образе 0.2.17 команд нового режима ещё нет.

Ручная последовательность ниже нужна при переходе существующей БД через V75, V82, V87–V91 или V93 для нескольких реплик, одной реплики с явным `platform.updateStrategy: RollingUpdate`, отдельных ролей миграций, прежних образов и Compose. С отдельной ролью миграций используйте этот порядок, даже если осталась только V95. Если все миграции уже применены, для обычного перезапуска отдельный Job не нужен.

Перед обновлением до 0.2.21 сверьте последнюю успешную миграцию Flyway с порядком перехода ниже. Обновите чарт, платформу, консоль и включённый сканер. В общих подключениях PostgreSQL без явных правил проверьте маски баз по стендам.

В разделе **Состояние платформы** настройте [контроль стендов и инцидентов](docs/platform-health.md). Для [подтверждения доставки](docs/delivery-evidence.md) подключите наблюдатель, который измеряет оба конца потока.

Для внешнего мониторинга в комплект входит скрипт `deploy/health/check_eyes.py`. Запускайте его независимо от Eyes на Python 3.9 или новее. Адреса внутренних сервисов, настройка доступа и значения кодов завершения описаны в [руководстве по мониторингу](deploy/health/README.md).

### Обновление и откат

В нативных образах платформы и сканера 0.2.17 системные библиотеки обновлены до пакетов Ubuntu 26.04 LTS с исправлением [CVE-2026-146838](https://ubuntu.com/security/notices/USN-9923-1). При зеркалировании проверьте новые дайджесты обоих образов и обновите отдельно работающие экземпляры `eyes-scanner`.

**При обновлении со схемы V94 нужна V95.** Она создаёт таблицу `scan_failure_response` для этапа и кода ответа при ошибке сканирования. В Standard с правами DDL эту миграцию применяет Flyway при запуске Platform. Если миграции выполняет отдельная роль, до запуска выдайте рабочей роли `SELECT`, `INSERT` и `UPDATE` на эту таблицу. Проверьте успешную запись V95 в `flyway_schema_history`.

**Если все миграции по V95 включительно уже применены, отдельная миграция не нужна.** Убедитесь, что Platform использует рабочую роль. Проверьте её права `SELECT`, `INSERT` и `UPDATE` на таблицу `scan_failure_response`. Недостающие права выдайте до запуска. Обновите чарт и образы вместе. В режиме ArgoSync выполните полный Sync и дождитесь успешного PostSync. Затем проверьте готовность платформы и состояние очереди сканирования.

**При первом переходе через V93 нужно окно обслуживания.** V93 добавляет столбцы к `scan_pool`, `scan_target` и `scan_work`. Старые подготовленные запросы с `SELECT *` могут перестать работать. На пустой базе установка остаётся автоматической.

**При обновлении с 0.2.15–0.2.17 со схемой V92 нужны V93–V95.** V94 обновляет представление `scan_source`. Если для одной сборки на другом стенде по-прежнему нужен манифест, свежий адрес образа со стенда с прямой публикацией остаётся доступным в рамках плана. После миграции проверьте доступ рабочей роли к обоим представлениям и перезагрузите открытые вкладки.

**При переходе с более ранних версий запланируйте окно обслуживания.** Для 0.2.14 с V80 предстоят миграции V81–V95, для 0.2.11–0.2.13 с V78 — V79–V95. Сделайте резервную копию и проверьте восстановление. До миграций остановите все прежние реплики и приостановите очистку SNAPSHOT и сигналы Debezium. Для V83–V86 используйте прямое подключение к PostgreSQL или пул в режиме сессий. Ниже приведён порядок перехода через V82, V87–V91 и V93. После обновления платформы и консоли перезагрузите ранее открытые вкладки.

**Проверка после выкладки**

1. В **Подключениях** откройте Config Server. Список проблемных стендов показывает последние результаты Eyes без контрольных запросов к внешним системам. Время попытки и время последнего успешного чтения могут отличаться. Выберите стенд, чтобы увидеть причину и до 12 имён затронутых сервисов.
2. Платформа при смене сборки ждёт штатного чтения Kubernetes и ставит в очередь сверку настроек. Реплики делят очередь через PostgreSQL. Если изменился только интерфейс, он заново запрашивает карту у платформы. Изменения подов и манифестов обрабатываются отдельно. Для отслеживания изменений ветки между выкладками нужны уведомления либо настроенная проверка ветки. При включённой проверке ветки в событийном режиме Eyes перед чтением приложений дополнительно запрашивает версию ветки один раз на сочетание сервера, профиля и ветки за проход стенда. Если приложение вернуло 403 или 404, новая версия ветки вызовет повторное чтение. Неизменившаяся версия сама по себе не вызывает повтор.
3. Если недоступна часть приложений, проверьте причину. Для временного сбоя повторы идут с увеличением интервала. После HTTP 404 в событийном режиме Eyes повторно проверит это приложение один раз через 5–5,5 минуты. Если 404 повторится, сверьте имя приложения, профиль и ветку. При HTTP 401 или 403 сначала исправьте доступ. После исправления нажмите **Обновить** для одного стенда.
4. Часы под карточкой означают, что это сведения из предыдущего успешного чтения того же приложения и пода. Они не подтверждают действующие связи и не участвуют в расчёте отказов. Если сменились под, профиль, ветка или источник, прежние сведения скрываются.

Для проверки раскладки откройте сервис из **Состояния платформы** и снимите выбор. На общей карте временно показанный остановленный сервис занимает своё место. Остальные карточки сохраняют позиции.
- **Перед обновлением сохраните снимок PostgreSQL и проверьте его восстановление в отдельную БД.** Зафиксируйте версию схемы, образы и настройки, включая ссылки на секреты. `helm rollback` возвращает манифесты Kubernetes с прежним адресом БД. Выполненные миграции Flyway остаются в базе.
- **Продление `license.key` без рестарта:** при обновлении Secret `eyes-license` платформа перечитывает смонтированный `/etc/eyes/license/license.key` автоматически в течение 1 минуты.

**В 0.2.11 изменена контрольная сумма V68.** Подходит для новой БД или исправной схемы до V67 включительно. Перед переходом проверьте все записи `SELECT version, success FROM flyway_schema_history WHERE version = '68'`. Если старая V68 уже применена, оставьте прежнюю БД с прежней версией приложения. Используйте отдельную пустую БД для нового теста или восстановите проверенную копию до V68. Не удаляйте строки истории и не выполняйте `repair` для обхода проверки. На пустой БД потребуется заново настроить Eyes.

Новая V68 сохраняет накопленные снимки без перезаписи таблицы. PostgreSQL 16+ создаёт вспомогательный индекс BRIN только на пустой таблице. Для существующей истории индекс можно построить в период низкой нагрузки после проверки его отсутствия, вне транзакции, только на PostgreSQL 16+ и с учётом схемы БД.

```sql
CREATE INDEX CONCURRENTLY source_snapshot_retention ON public.source_snapshot
    USING brin ((LEAST(taken_at, checked_at)))
    WITH (pages_per_range = 16, autosummarize = on);
ANALYZE public.source_snapshot;
```

При отсутствии индекса очистка работает по времени проверки снимка. В чарте `platform.updateStrategy: Auto` выбирает `Recreate` для одной реплики и `RollingUpdate` для нескольких. По умолчанию `platform.startupTimeoutSeconds` равен 1800, `platform.progressDeadlineSeconds` равен 2400.

**Первый переход через V82, в том числе с V81, требует окна обслуживания.** В одной транзакции V82 строит индексы и меняет ограничение в `scan_pool`. Старая очередь может одновременно удерживать строку пула и ждать записи в `scan_event`. Для нескольких реплик используйте ручной порядок ниже. На пустой БД платформа может выполнить миграции при первом запуске.

**V85 и V86** строят индексы по digest на `build_manifest_catalog` и `service_manifest` через `CONCURRENTLY` вне транзакции. Как и для V83–V84, нужен прямой доступ к PostgreSQL или пул в режиме сессий. При обычном запуске заложите в `platform.startupTimeoutSeconds` время на построение обоих индексов и старт приложения, а `platform.progressDeadlineSeconds` задайте с запасом сверх этого срока. Проверьте свободное место. Если процесс прерван до записи результата, незавершённый индекс будет пересоздан при повторе. При `success = false` остановите обновление и проверьте причину на копии. Для отката используйте проверенный снимок, сохранив историю Flyway.

**При первом переходе с версии схемы ниже V75 на V75 или выше выделите окно обслуживания.** V75 добавляет столбец в `service_manifest` и представление `current_service_manifest`. Подготовленный запрос старой реплики внутри транзакции может вернуть ошибку `cached plan must not change result type`. У пользователя в этот момент возможен HTTP 500 при открытии карты. Блокировка Flyway координирует миграции, но оставляет старым процессам возможность читать БД.

**Первый переход на V87–V91.** Выделите окно обслуживания. Убедитесь, что прежние процессы записи остановлены до изменения схемы. При нескольких репликах стратегия `Auto` допускает смешивание версий. Приостановите очистку SNAPSHOT и отправку сигналов Debezium на всё окно обслуживания.

V87 создаёт таблицы для ссылок на прежние снимки настроек. Platform заполняет их порциями после запуска. V89 создаёт общее хранилище предпросмотров заявок ФС. V91 позволяет отметить ожидание свежего чтения настроек, пока фоновое заполнение ещё не нашло прежний снимок. Такая отметка не подтверждает наличие данных. До возврата к прежней версии проверьте совместимость со строками, у которых отсутствуют и номер снимка, и его digest.

V92 сохраняет последний выбор манифеста для каждого стенда, сервиса и digest образа при смешанной выкладке. Первое полное наблюдение после обновления заполнит `mixed_manifest_selection` и запросит пересчёт настроек. Рабочей роли Platform нужны `SELECT`, `INSERT` и `UPDATE` для этой таблицы.

Ожидание блокировки для `scan_pool` (V88), `record_creation_request` (V90), `source_snapshot_ref` (V91) и `build_manifest_deployment` (V92) ограничено пятью секундами. При таймауте (`55P03`) проверьте оставшиеся подключения и историю Flyway. Если в истории только успешные записи, устраните причину и повторите запуск платформы или выбранного задания миграции. Flyway продолжит с первой неприменённой миграции.

Если миграции выполняет отдельная роль, проверьте права рабочей роли Platform на новые объекты в схеме Eyes. Для представлений `scan_source` и `scan_approved_source` требуется `SELECT`. Для последовательности `scan_reconcile_generation` из V88 нужны `USAGE` для `nextval` и `SELECT` для чтения `last_value`. Выдайте эти права только на данную последовательность. После восстановления проверьте сохранность значения и прав.

- Перед остановкой дайте пользователям завершить начатый предпросмотр заявок ФС в течение десяти минут или предупредите, что потребуется повторный просмотр. Подтверждения из памяти старых реплик в БД не переносятся.
- Во время обновления закройте доступ клиентов. При ручном обновлении сначала обновите схему, затем Platform и после неё Console. При одном Sync открывайте доступ только после проверки готовности всех компонентов. Старые клиенты могут сохранять закладки без `requestId` с обновлением совпавшей записи. У квитанций, сохранённых до обновления, отсутствует связь с исходной закладкой. Повтор такого ключа даст `409 BOOKMARK_CHANGED`. Перечитайте список и проверьте нужную закладку перед новым действием.
- Возобновляйте очистку только после свежего чтения Kubernetes и сверки привязок сборок по каждому стенду, в том числе вне фильтра сканера. Если история неполна, сохраняйте спорные сборки. Для сигналов получите свежие данные коннектора и публикации, затем создайте новый предпросмотр. При возврате к старой версии оставьте очистку и сигналы выключенными. Сверьте квитанции, заявки, очередь и факты развёртывания, записанные после резервного копирования.

**Ручной порядок перехода через V75, V82, V87–V91 или V93 и обновления с отдельной ролью миграций**

1. Закройте доступ пользователей и клиентов API. Приостановите публикации CI, сканеры, фоновые задания, автомасштабирование и автоматическую синхронизацию GitOps. Дождитесь завершения запросов. В Helm или Argo CD примените отдельным шагом новый чарт с `platform.upgradeMode: Standard`, `platform.replicas: 0` и `platform.migrationJob: false`. **До миграции** остановите все старые экземпляры платформы, работающие с этой БД, включая реплики в других кластерах. В Quickstart Compose остановите сервис `platform`, оставив PostgreSQL запущенным.
2. Проверьте подключения в целевой БД. В `pg_stat_activity` не должно остаться сессий платформы, включая `idle`. Если есть внешний пул, проверьте и его. Пока подключения остаются или старые процессы могут запуститься снова, отложите обновление. Выполните запрос из отдельной сессии администратора в БД Eyes и сверьте результат с учётными записями платформы.

   ```sql
   SELECT usename, state, count(*)
   FROM pg_stat_activity
   WHERE datname = current_database() AND backend_type = 'client backend'
     AND pid <> pg_backend_pid()
   GROUP BY usename, state
   ```

3. В Helm или Argo CD оставьте `platform.replicas: 0`. Job и Deployment используют общие настройки доступа к БД. Для отдельной роли миграций сохраните рабочие настройки и укажите для той же БД её Secret в `database.secret.name` и ключи в `database.secret.usernameKey` и `database.secret.passwordKey`. Если `usernameKey` пуст, смените `database.username`. Включите `platform.migrationJob: true` и выполните отдельную синхронизацию. Дождитесь `Complete` у Job миграции. Для Job задайте `platform.progressDeadlineSeconds` с запасом на **суммарное** время всех ожидающих миграций. В Helm используйте `--wait --wait-for-jobs` с `--timeout` больше этого срока. При ошибке оставьте платформу остановленной и проверьте лог Job. После исправления причины удалите только неудачный Job перед повтором. В Quickstart Compose с новым образом и теми же параметрами БД выполните `docker compose run --rm --no-deps -e EYES_MIGRATE_ONLY=true platform`. Для отдельной роли миграций добавьте перед `platform` параметры `-e PLATFORM_DB_USER -e PLATFORM_DB_PASSWORD`. Передавайте их из защищённого окружения только на время этой команды. Дождитесь кода выхода 0.
4. После успеха в Helm или Argo CD оставьте `platform.replicas: 0`, задайте `platform.migrationJob: false` и верните ссылки рабочей роли и исходное имя пользователя. Примените изменения отдельным шагом. В Compose уберите режим миграции и временные переменные. Убедитесь, что Platform использует рабочую роль. Проверьте её права `SELECT`, `INSERT` и `UPDATE` на таблицу `scan_failure_response`. Недостающие права выдайте до запуска.
5. Запустите одну реплику новой версии (для Helm укажите `--set platform.replicas=1`). Дождитесь готовности, проверьте успешные записи в `flyway_schema_history`, вход, карту и историю манифестов. Повторный запуск на копии базы должен сохранить данные и число выполненных миграций.
6. После успешной проверки верните штатное число реплик. Сверьте версии и готовность всех экземпляров, затем откройте доступ и возобновите задания, масштабирование и GitOps с учётом ограничений на очистку и сигналы.

**Возврат на копию БД.** Выделите окно обслуживания. При смене адреса через `RollingUpdate` старая и новая реплики могут одновременно обслуживать запросы. Клиент может получить данные из обеих баз даже при HTTP 200.

1. Закройте доступ пользователей и клиентов API. Приостановите публикации CI, сканеры, фоновые задания, автоматическое масштабирование и синхронизацию GitOps. Дождитесь завершения запросов. Остановите все реплики платформы, проверьте отсутствие подключений Eyes к БД.
2. Сохраните и проверьте отдельную резервную копию текущей БД. Восстановите исходный снимок в другую пустую БД. Сверьте все изменения записей после снимка, включая удаления. Сохраните обе базы и согласуйте перенос изменений с владельцами данных.
3. В закрытом контуре запустите одну совместимую реплику, явно указав адрес восстановленной БД. Перенесите согласованные изменения поддерживаемыми средствами. Пока остаются расхождения, не открывайте доступ. Если перенос невозможен, сохраните текущую БД и версию приложения для восстановления работы.
4. Проверьте готовность, версию схемы, вход, историю манифестов и пользовательские данные. Верните остальные реплики, проверьте адрес БД у каждой, затем возобновите трафик, задания, масштабирование и GitOps с проверенными настройками. На прежней версии оставьте очистку каталога и отправку сигналов выключенными.

### Частые проблемы на старте

| Симптом | Причина | Решение |
|---|---|---|
| `ImagePullBackOff` / `manifest unknown` | При пуше образов изменился digest манифеста или не указан `image.pullSecrets` | Загрузить через `skopeo copy --preserve-digests` или обновить `digest` в `images.values.yaml`; проверить `image.pullSecrets` |
| `eyes-platform` не проходит `startupProbe` / ошибка подключения к БД | Закрыт `NetworkPolicy` egress к БД, неверный `sslmode` или нет корпоративного CA | Проверить `networkPolicy.platformEgress` (CIDR/порт 5432), Calico `podLabels` и `trust.configMap` |
| `PKIX path building failed` при подключении к БД / Config Server / IdP | Не смонтирован корневой CA организации | Положить `.pem` в ConfigMap, указать `trust.configMap` и убедиться, что `platform.nativeImage: true` |
| `502 Bad Gateway` на `/platform/*` в консоли | `eyes-platform` и `eyes-console` разнесены по разным сетевым сегментам с запретом прямого `ClusterIP` или DNS находится вне `kube-system` | Разместить `platform` и `console` в одном сегменте (`nodeSelector`), при DNS в другом namespace указать `networkPolicy.dns.namespace` (либо `networkPolicy.enabled: false`) |
| `eyes-rbac-for-sec.yaml` пустой | В `eyes-site.yaml` `kubernetes.enabled: false` (дефолт) | Ожидаемо при подключении кластеров через UI; для in-cluster RBAC включите `kubernetes.enabled: true` и `kubernetes.stands` |
