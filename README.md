# Eyes 0.2.10 — Комплект развёртывания (Helm / Argo CD / Docker Compose)

Чистый репозиторий манифестов и документации для развёртывания платформы **Eyes 0.2.10** (`linux/amd64`) в закрытом корпоративном контуре. Не содержит исходного кода продукта, бинарных архивов и секретов — подходит для прямого импорта во внутренний Git / GitOps (Argo CD).

- **Интерактивный конфигуратор установки (веб-страница):** [**Открыть `INSTALL.html` в браузере**](https://yigittushka.github.io/eyes-releases/INSTALL.html) *(в закрытом контуре после `git clone` просто откройте локальный файл `INSTALL.html` — работает офлайн без внешних запросов)* — он проверит пререквизиты, соберёт `eyes-site.yaml` под ваш контур и подставит адреса во все команды.
- **Полное руководство по установке и ИБ:** [`INSTALL.md`](INSTALL.md)
- **Справочник всех параметров Helm-чарта:** [`HELM-VALUES.md`](HELM-VALUES.md)
- **Автосканирование JVM (`eyes-scanner` в K8s / Docker / VM / Jenkins):** [`manifest-scanning.md`](manifest-scanning.md)
- **Интеграция в CI/CD пайплайны:** [`ci/README.md`](ci/README.md)
- **Инвентаризация Argo CD:** [`argocd-inventory.md`](argocd-inventory.md)
- **Офлайн-архив `eyes-0.2.10-amd64.tar.gz` (для air-gap без зеркала реестра):** вкладка [**Releases (`v0.2.10`)**](https://github.com/yigittushka/eyes-releases/releases/tag/v0.2.10)

---

## Верифицированные OCI-образы релиза `0.2.10` (`linux/amd64`)

| Компонент | Образ (в зеркале реестра) | Digest (`sha256`) | Профиль контейнера |
|---|---|---|---|
| Платформа | `<registry-mirror>/yigitturdeiv/eyes-platform:0.2.10` | `sha256:7dad27a87c427503b3c2c656dbac8d5b56f2265b5d0c783c8ba725cfa1698d44` | Distroless Native, `UID 10001`, без `sh`/JDK |
| Веб-консоль | `<registry-mirror>/yigitturdeiv/eyes-console:0.2.10` | `sha256:bfeb5d3885c00bed02fafd2af7cbfd7834605dc3bcba5873c67a8d2c8b1c9af4` | Nginx unprivileged, `UID 101`, офлайн `/docs.html` |
| Сканер и раннер | `<registry-mirror>/yigitturdeiv/eyes-scanner:0.2.10` | `sha256:032532ce11ec0464ac1c32e994a18eaee26997ea3087665ac35a9dabd0412e65` | Distroless, `UID 10001`, `eyes-runner` + `jvm/go/dotnet/python` |

---

## Обновление с 0.2.8

**Запланируйте окно обслуживания.** В 0.2.8 схема PostgreSQL заканчивается на V59. При запуске 0.2.10 Flyway применит миграции до V78.

1. Сохраните резервную копию PostgreSQL и проверьте восстановление в отдельной БД. Сохраните текущие настройки, ссылки на секреты и версии образов. Оцените время и объём WAL для V68 на копии базы. В PostgreSQL 15 понадобится место для перезаписи `source_snapshot` вместе с индексами.
2. Приостановите входящие запросы, публикацию из CI, сканеры, фоновые задания, автоматическое масштабирование и синхронизацию GitOps. Дождитесь окончания текущих запросов. Перед V75 **остановите все старые экземпляры платформы** с доступом к этой БД. Смешивание версий может вызвать ошибки чтения карты.
3. Запустите одну новую реплику. Дождитесь завершения миграций и готовности приложения. Проверьте вход, карту, диагностику и публикацию тестового манифеста. Затем верните остальные реплики и возобновите работу клиентов. Обновите внешние раннеры и шаблоны CI. При откате `helm rollback` оставляет уже выполненные миграции в БД. [Подробный порядок обновления и отката](INSTALL.md#обновление-и-откат).

Для команды `check` на закрытом стенде настройте отдельный `EYES_CHECK_TOKEN` в CI и `manifests.checkTokenSecret` в Helm. Старые манифесты с пропущенными обязательными полями или несогласованными ссылками в цепочках потребуется пересобрать и опубликовать заново.

- [Состояние платформы и инциденты](docs/platform-health.md)
- [Внешняя проверка работоспособности](deploy/health/README.md)
- [Как подтверждать доставку данных](docs/delivery-evidence.md)

Обновите весь [чарт](deploy/helm/eyes/README.md), сохранив собственные файлы значений. Перенесите локальные правки стандартного `values.yaml` в файл окружения, включая параметры сети и доступа к реестру. Подключите [images.values.yaml](images.values.yaml) последним и сверьте все три digest с вашим зеркалом. В Argo CD проверьте также параметры, которые могут переопределить значения из файлов.

Для обновления только платформы и консоли оставьте сканер выключенным. Действующую установку с ручным ключом можно обновить, сохранив `scanner.existingSecret`. Генерация ключа включается отдельно. При переходе с внешнего раннера учитывайте, что все исполнители используют общий ключ очереди.

### Первое включение автоматического ключа через Argo CD

1. В файле окружения задайте `scanner.autoGenerateToken: true` и `scanner.enabled: false`. Выполните полный Sync. Убедитесь, что Job инициализации завершился успешно. Для этого нужен доступ создать ресурсы чарта, включая Secret, ServiceAccount, Job, Role и RoleBinding. В [руководстве](HELM-VALUES.md) описаны проверка прав и диагностика.
2. Подготовьте в namespace Eyes Secret с ключом `.dockerconfigjson` и доступом на чтение образов приложений. Имя `eyes-apps-pull` в примере замените фактическим. Задайте адрес платформы и выполните ещё один полный Sync.

```yaml
scanner:
  enabled: true
  autoGenerateToken: true
  platformUrl: https://eyes.example.org/platform
  registrySecret: eyes-apps-pull
  parallel: 1
```

3. В разделе **Подключения → Источники → Автосканирование** выберите Eyes Scanner для стендов. Начните с одного JVM-сервиса без манифеста. Дождитесь «Готово» для digest развёрнутого пода. Успех Job подтверждает готовность ключа. Первое задание проверяет доступ к образу приложения.

При повторном Sync команда проверяет существующий ключ. Для ротации увеличьте `scanner.tokenGeneration`. Подробности см. в [инструкции по автосканированию](manifest-scanning.md#запуск-через-helm-без-ручного-списка-сервисов).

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

### 5. Подключить источники стендов и `eyes-scanner:0.2.10`
1. В **Подключения → Источники → Добавить подключение** подключите в read-only режиме **Kubernetes** (`стенд=namespace`), **Config Server**, **БД сервисов**, **Kafka**, **трассы**.
2. Подключите сканирование кода из `<registry-mirror>/yigitturdeiv/eyes-scanner:0.2.10`:
   - **Автосканирование JVM.** Выберите Eyes Scanner и настройте отдельный Deployment через Helm или службу на ВМ. [Инструкция](manifest-scanning.md).
   - **Jenkins по запросу Eyes.** Создайте задание по [Jenkinsfile.scan](ci/Jenkinsfile.scan), настройте параметр `DISPATCH_ID` и доступы через Jenkins Credentials. [Порядок настройки](manifest-scanning.md#jenkins).
   - **Или шаг в CI/CD пайплайне:** выпустите `EYES_TOKEN` в **Манифесты из CI/CD** и вызывайте `eyes-scanner:0.2.10 publish` / `publish-build` (примеры — в [`ci/README.md`](ci/README.md)).

---

## Альтернатива: быстрый пилот на одной ВМ (Docker Compose)

Используйте [`compose.yaml`](compose.yaml) и вкладку **Docker Compose → `Зеркало реестра (docker pull)`** в [**конфигураторе `INSTALL.html`**](https://yigittushka.github.io/eyes-releases/INSTALL.html) (подробно — в [`INSTALL.md` § 5](INSTALL.md#5-вариант-для-быстрого-пилота-docker-compose)).
