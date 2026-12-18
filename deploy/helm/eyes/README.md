# Чарт Eyes

Платформа и консоль в Kubernetes: два Deployment по две реплики, Service, вход снаружи (Ingress) значениями. База — PostgreSQL организации: в чарте её нет.

Для быстрого UI-first запуска начните с [руководства по установке](../../../INSTALL.md) и минимального шаблона [values-quickstart.yaml](values-quickstart.yaml). Ниже — полный справочник всех параметров чарта.

## Что положить до установки

Не передавайте секреты в values или параметрах Argo CD. Укажите имена существующих Secret и ключи в них.
Для раннера можно [создать ключ в кластере](#автоматический-ключ-раннера). По умолчанию эта возможность выключена.

| Значение | Что в секрете |
|---|---|
| `database.secret` | пароль платформы к её базе (и имя пользователя, если задан `usernameKey`) |
| `license.secret` | ключ лицензии; монтируется файлом, платформа перечитывает его сама |
| `connections.encryptionKeySecret` | опциональный ключ AES-256 (32 байта Base64) для шифрования паролей/токенов коннекторов из UI; если не задан, генерируется и хранится в БД платформы |
| `admin.passwordSecret`, `settings.passwordSecret`, `data.passwordSecret` | пароль администратора, учётной записи сервера настроек, учётной записи каталогов баз |
| `settings.caSecret` | опциональный PEM CA для HTTPS-соединений с сервером настроек |
| `auth.oidc.clientSecret` | пароль конфиденциального клиента Keycloak |
| `auth.oidc.sessionEncryptionKeySecret` | опциональный ключ шифрования учётных данных OIDC-сессии в PostgreSQL |
| `auth.oidc.caSecret` | PEM-сертификаты корпоративного CA для соединений платформы с Keycloak |
| `manifests.publishTokenSecret` | токен сборок для проверки и публикации манифестов |
| `mcp.tokensSecret` | пары `клиент=токен` для MCP |
| `image.pullSecrets` | доступ к реестру образов |
| `scanner.existingSecret` | в ручном режиме ключ `runner-token` для очереди Eyes |
| `scanner.registrySecret` | Secret типа `kubernetes.io/dockerconfigjson` с правами pull на образы приложений |
| `scanner.sourcesSecret` | для ручного режима вместо `registrySecret` укажите Secret с ключом `sources` |

## Вход через Keycloak

Включите `auth.oidc.enabled`, задайте issuer конкретного realm, ID клиента и публичный HTTPS-адрес консоли в `auth.oidc.publicUrl`. Укажите Secret конфиденциального клиента в обязательном `auth.oidc.clientSecret`. Готовый блок `auth.oidc` можно собрать в интерактивном конфигураторе [INSTALL.html](../../../INSTALL.html).

В Keycloak включите Client authentication и Standard flow с PKCE `S256`. Зарегистрируйте точный callback `https://eyes.example.test/platform/api/platform/auth/oidc/callback` и post-logout redirect URI `https://eyes.example.test/`. Для отзыва сессий из Keycloak укажите Backchannel logout URL `https://eyes.example.test/platform/api/platform/auth/oidc/backchannel-logout` и включите Backchannel logout session required для выхода из конкретной сессии. Keycloak должен иметь доступ к этому HTTPS-адресу. В `networkPolicy.platformEgress` разрешите платформе HTTPS к issuer и адресам discovery, token, JWKS и UserInfo, которые использует realm. Для TLS с корпоративным CA укажите `auth.oidc.caSecret`.

Оставьте `basic` среди стандартных client scopes в Keycloak 26 при ручной настройке клиента. Этот scope добавляет `sub` в access token. Клиенту нужен обычный refresh token для обновления ролей. Проверка с Keycloak покрывает ротацию refresh token с нулевым лимитом повторного использования.

Пути к ролям и группам задаёт `auth.oidc.rolesClaims`, соответствия платформенным ролям — `auth.oidc.roleMapping`. При отсутствии соответствий вход отклоняется. Роль по умолчанию можно задать явно, например `auth.defaultRole: viewer`. При включённом SSO настройки по умолчанию требуют вход для API и потока событий. `auth.requireAuthentication: false` открывает чтение, а `auth.localAdminEnabled: true` включает аварийный вход с учётной записью из `admin`.

Платформа перепроверяет роли при запросе или проверке активного SSE после интервала `auth.oidc.roleRecheckSeconds`. Значение по умолчанию составляет 60 секунд, диапазон от 1 до 3600. Refresh token хранится в зашифрованном виде. Можно указать `auth.oidc.sessionEncryptionKeySecret` с одинаковым для всех реплик ключом из 32 случайных байтов в Base64. Без отдельного ключа ключ шифрования выводится из секрета клиента. Отдельный ключ позволяет ротировать секрет клиента без смены ключа шифрования. При смене ключа шифрования активные OIDC-сессии проходят вход заново.

TeamService определяет членство по подтверждённому Keycloak адресу `email` или по `preferred_username`, явно записанному у участника в `teams.yaml`. `auth.teamEditRoles` ограничивает, какие роли участника могут менять карточки сервисов своей команды. Пустой список оставляет глобальное право редактирования карточек, которое по умолчанию есть у администратора. Доступ к экспериментальному разделу «Анализ» (`/analysis`: DSL-запросы к графу, Scorecards, инициативы миграции и правила токсичности) по умолчанию закрыт; его открывают списком пользователей/email в `auth.analysisAllowedUsers` или флагом `auth.analysisPublic: true`.

При включённом SSO издатели манифестов передают отдельный Bearer-токен из `manifests.publishTokenSecret`. Проверка `dryRun` на закрытом стенде тоже требует этого токена. Штатный GitLab-шаблон `.eyes-reader-check` выполняет проверку без токена и рассчитан на открытый тестовый стенд. MCP продолжает использовать `mcp.tokensSecret`. Для явного включения OIDC в MCP задайте `mcp.oidcAudience` и настройте в Keycloak эту аудиторию в access token.

#### Каталоги БД стенда

У каждого сервера в `data.catalogs` свой идентификатор и ссылки на ключи существующего Secret.
Сервера можно подключать к одному стенду. Учётным записям каталогов требуются только права чтения метаданных (без чтения пользовательских данных).

```yaml
data:
  catalogs:
    - id: inventory-mysql
      environment: test
      engine: mysql
      url: jdbc:mysql://mysql.database.svc.cluster.local:3306/inventory
      databases: [inventory]
      usernameSecret: {name: inventory-catalog, key: username}
      passwordSecret: {name: inventory-catalog, key: password}
```

Выберите образ платформы с драйвером этого движка и разрешите исходящее соединение к серверу в
`networkPolicy.platformEgress`. Существующие настройки `data.sources` задают PostgreSQL и совместимы с `data.catalogs`.

`data.postgresRoutineBodies: true` включает извлечение имён таблиц из простых SQL-тел функций
и процедур PostgreSQL 14+. По умолчанию используются связи из `pg_depend`. В снимок записываются
только подтверждённые имена и их происхождение.

Для Redis укажите `data.redisCatalogs` с `id`, `environment`, `address` (`rediss://` для TLS) и ссылками на Secret. Для постоянного хранилища укажите `durableStore: true`. Чтение расписания RDB отдельно включается через `inspectRdbSchedule: true`. Выборка ключей для отдельного узла включается через `keyspaceScopes`, например `[{id: orders, prefix: "order:"}]`.
Для MongoDB, Elasticsearch и OpenSearch используйте `data.documentCatalogs` с теми же ссылками,
`engine`, `url` и явным списком `scopes` (базы MongoDB или шаблоны индексов). MongoDB может указать `authDatabase`.
На один стенд можно добавить несколько источников. Укажите разрешённые адреса этих серверов в политике сети.

#### Каталоги брокеров

Список `brokers.kafka` задаёт кластеры по ID и стенду. Укажите адреса `bootstrapServers` и точный
протокол подключения. В установке с SASL передайте имена ключей Secret, как в примере.

```yaml
brokers:
  kafka:
    - id: trading-kafka
      environment: test
      bootstrapServers: [trading-kafka.messaging.svc.cluster.local:9093]
      protocol: SASL_SSL
      mechanism: SCRAM-SHA-512
      usernameSecret: {name: trading-kafka-catalog, key: username}
      passwordSecret: {name: trading-kafka-catalog, key: password}
      topicPrefixes: [orders.]
      groupPrefixes: [orders-]
```

Для собственного CA задайте `trustCertificatesSecret` с PEM. Для взаимного TLS укажите
`clientCertificatesSecret` и `clientKeySecret`. Для GSSAPI укажите `kerberosKeytabSecret`,
`kerberosPrincipal` и при необходимости `kerberosService`. Чарт монтирует keytab как файл только для чтения.

`brokers.schemaRegistries` и `brokers.kafkaConnect` привязываются к ID кластера через `kafkaSource`.
Укажите URL и, если сервер требует вход, ссылки на пару username/password либо на ключ токена. В
`brokers.rabbitmq` укажите URL Management API и отдельный `vhost` для каждого источника. Ссылки на
пользователя и пароль обязательны. Разрешите подключения к выбранным адресам через
`networkPolicy.platformEgress`.

#### Сбор манифестов JVM

Исполнители для работающих версий и событий после push выбираются в консоли в разделе
«Подключения → Источники → Автосканирование». Файл `eyes-scan-plan.json` из офлайн-мастера
загружается в эту форму. В Helm задаются подключения, общие для всей установки.
Для событий используйте `EYES_SCAN_EVENT_TOKEN`. Только для вызова Jenkins нужны
`EYES_SCAN_JENKINS_JOB`, `EYES_SCAN_JENKINS_USER` и `EYES_SCAN_JENKINS_TOKEN`.
Передайте их через `platform.extraEnv[].valueFrom.secretKeyRef` и разрешите исходящий
HTTPS до адреса Jenkins в `networkPolicy.platformEgress`. Eyes Scanner соединяется с Eyes сам.
При смене значений Secret, переданных через окружение, обновите Pod бэкенда.

**Один Eyes Scanner на все стенды.** Включите его в том же приложении Argo CD.
Отдельный Deployment с одной репликой забирает задания из общей очереди. По умолчанию он выключен.
Раннер не получает токен ServiceAccount и права на API Kubernetes. Не нужны Jenkins, Docker Socket
или отдельная установка на каждом стенде.

Для автоматического выбора доступа нужен образ с поддержкой `EYES_REGISTRY_CONFIG`.
Исходный сканер версии 0.2.6 поддерживает только ручной режим с файлом `sources`.
Сканер 0.2.7 поддерживает `registrySecret` с готовым ключом. Для автоматической генерации
используйте новый образ, в справке которого есть команда `init-runner-token`. В 0.2.7 её нет.

##### Автоматический ключ раннера

Для первой установки выполните два полных Sync. Оба раза используйте тот же релиз, кластер и namespace.
В уже работающей установке с внешним раннером сначала запланируйте переключение. Все исполнители
делят один ключ, поэтому прежние VM и Jenkins потеряют доступ после переключения.

**1. Подготовьте ключ и проверьте права.** Для установки без сканера добавьте в текущие значения
настройки ниже. Убедитесь, что Argo CD читает этот файл в `Application → Details → Manifest → spec.source.helm.valueFiles`
или в соответствующем элементе `spec.sources`. Укажите digest совместимого образа в `images.values.yaml`
или в `scanner.image.digest`. Для зеркала берите фактический digest образа в нём.

```yaml
scanner:
  autoGenerateToken: true
  enabled: false
```

* В Argo CD откройте **Applications → eyes → Details → Summary**. Запишите Project и Destination.
  В **Settings → Projects → ваш проект → Summary** проверьте ограничения для namespaced-ресурсов.
  Нужны `Secret`, `ServiceAccount`, `batch/Job`, `rbac.authorization.k8s.io/Role` и `RoleBinding`,
  а при включённых сетевых политиках ещё `networking.k8s.io/NetworkPolicy`. Для рабочего запуска нужен `apps/Deployment`.
  Если раздел проектов скрыт, ориентируйтесь на результат Sync.
* При Auto-Sync первый коммит уже применит подготовку. Перед слиянием проверьте, что в нём нет посторонних изменений.
  При ручной синхронизации откройте **Diff**. Для подготовки с теми же остальными values и версией чарта
  Deployment платформы и консоли остаются прежними. **Dry Run** не запускает Job.
* Выполните **Sync → Synchronize** для всего приложения. Выбор отдельных ресурсов пропускает hooks.
  Оставьте Force и Replace выключенными. В **Last Sync Result → Resources** найдите Job `eyes-init-1`
  и результат `Succeeded`. После успеха Argo CD удаляет Job. При ошибке откройте Pod этого Job → Logs.
  Для имени релиза `eyes` в дереве останется Secret `eyes-runner-1`. Открывать его содержимое не нужно.
* При прямом Helm используйте `--wait --wait-for-jobs` и проверяйте результат Job соответствующей ревизии.

| Что видно | Что проверить |
|---|---|
| `permission denied` для `applications, sync` | Право пользователя запустить Sync в Argo CD |
| `not permitted in project` | Ограничения AppProject на указанный ресурс и назначение |
| `forbidden` при применении Role, RoleBinding или Secret, `attempting to grant` | Права учётной записи Argo CD в целевом кластере |
| `Runner Secret GET failed (HTTP 403)` или `PATCH ... 403` | Role и RoleBinding для `eyes-runner-init`, правила допуска к Secret |
| `ImagePullBackOff` или `Pending` | Доступ к образу сканера через `image.pullSecrets`, digest и архитектура узла |
| Неизвестная команда `init-runner-token` | Проверьте digest сканера. Для старого образа отключите автогенерацию и используйте готовый Secret |
| Ошибка TLS или тайм-аут Job | `kube-root-ca.crt`, маршрут до Kubernetes API, порты и адреса в `networkPolicy.kubernetesApi` |

**2. Подключите сканер.** Измените тот же блок, сохранив образ и `autoGenerateToken: true`.
Поставьте `enabled: true`, задайте `platformUrl`, `registrySecret` и `parallel` по примеру ниже.
Параметр `existingSecret` оставьте со значением по умолчанию. Уберите отдельное назначение
`EYES_SCAN_RUNNER_TOKEN` из `platform.extraEnv`. Если раньше выдавали ключ через UI, отзовите его
перед переключением после остановки прежних исполнителей. При отключении автоматического режима
платформа снова использует сохранённый в БД хеш ручного ключа, если он не был отозван.

После полного Sync дождитесь готовности всех реплик платформы и сканера. В **Подключения → Источники →
Автосканирование → Настроить** проверьте «Ключ задан при установке». Для первого запуска выберите
Eyes Scanner (в старом интерфейсе Linux / VM), один стенд, один сервис без манифеста и один поток.
Отключите «После публикации образа» и сохраните. Проверьте свежий контакт и статус «Готово» у выбранного digest.
Успешный Job проверяет создание ключа. Доступ к реестру приложений проверяет первое реальное задание.

**Как устроено обновление.** В волне −2 чарт подготавливает Secret без `data`, отдельную учётную запись
и разрешение `get` и `patch` только для этого имени. При `rbac.create: false` такое разрешение должно
уже существовать. В волне −1 Sync hook запускает встроенную в образ команду `init-runner-token`.
Она создаёт 32 случайных байта, сохраняет ключ
и делает Secret неизменяемым одним условным PATCH. При повторном Sync Job проверяет существующий ключ.
В волне 0 платформа получает ссылку на ключ через `secretKeyRef`, сканер монтирует его файлом.
Доступ к API Secret нужен только Job. Тело ключа в манифестах и логах Job отсутствует.

Для ротации увеличьте `scanner.tokenGeneration` с 1 до 2 и выполните полный Sync. Новое имя Secret
обновит оба Deployment. При потере Secret или восстановлении после отката также выберите новый номер.
До завершения выката возможны краткие отказы авторизации. После успешного перехода проверьте удаление
прежнего Secret через Prune. Не используйте повторно старые номера и не удаляйте активный Secret.

##### Ручной ключ и общие параметры подключения

```yaml
scanner:
  enabled: true
  platformUrl: https://eyes.example.org/platform
  existingSecret: eyes-runner
  registrySecret: eyes-apps-pull
  parallel: 1
```

1. Только в ручном режиме подготовьте в namespace установки Secret `eyes-runner` с ключом `runner-token`. Сохраните в нём
   выпущенный в консоли ключ раннера без префикса Bearer. Ключи CI и уведомлений для этого не подходят.
2. Укажите в `scanner.registrySecret` имя существующего Secret с ключом `.dockerconfigjson` в том же
   namespace. Используйте отдельную учётную запись с правом pull только на нужные проекты. Одна запись
   хоста в `auths` разрешает выбор этих учётных данных для всех его репозиториев. Ограничьте права
   в самом реестре. Не храните значения ключей и паролей в Git.
3. Задайте `scanner.image.digest` и `scanner.architecture` из поставки, если они ещё не установлены
   в `values.yaml` или `images.values.yaml`. Для загрузки самого сканера служат `image.registry`
   и `image.pullSecrets`. При размещении сканера в другом проекте задайте его префикс в
   `scanner.imageRegistry`. Убедитесь, что kubelet может скачать этот образ.
4. Проверьте доступность `scanner.platformUrl` по HTTPS без суффикса `/api/platform`. Корпоративный
   CA берётся из `trust` или `scanner.caConfigMap`. При включённых NetworkPolicy входящие соединения
   закрыты, исходящие по умолчанию разрешены до DNS и TCP/443. Ограничьте `scanner.egress` адресами
   Eyes и реестра. Учтите нестандартные порты.
5. Сверьте Diff и выполните Sync. При имени релиза `eyes` добавятся Deployment и ServiceAccount
   `eyes-scanner`, а при включённой сетевой политике также NetworkPolicy.

Платформа передаёт в задании `image` и digest. Для `registry.example.org/shop/orders:dev`
сканер использует запись `auths` хоста `registry.example.org` и читает `shop/orders` по digest.
Новый сервис в разрешённом проекте подхватывается автоматически. Реестр должен быть задан явно.
Учитывается порт. Если в `auths` есть пути, выбирается самый длинный совпадающий путь по полным
сегментам. Например, `shop` подходит к `shop/orders` и не подходит к `shop-test/orders`.
Сканер читает Secret после получения каждого задания. После обновления файла kubelet следующий запуск
задания использует новый доступ. После ротации ручного ключа раннера, файла `sources` или внешнего CA
увеличьте строку `scanner.credentialsRevision` и повторите Sync.

Поддерживаются `auth` либо `username` и `password`, HTTPS Basic и обмен на Bearer с правом pull
у того же HTTPS-хоста и порта. Маски, внешние сервисы выдачи токенов, переходы по редиректам
и локальные credential helpers не поддерживаются. Для нестандартной маршрутизации, статического
заголовка авторизации или явного пути к JAR оставьте `registrySecret` пустым и задайте
`scanner.sourcesSecret` с ключом `sources`. Формат описан в `manifest-scanning.md`.

#### Потоковое чтение и первый проход

Нужен образ с потоковым `eyes-runner`. В 0.2.8 слой целиком сохранялся во временный файл.
При обновлении проверьте digest сканера и уберите старое переопределение `scratchSize: 4Gi`.
Чарт монтирует в `/tmp` том `emptyDir` с `medium: Memory`. В логах `doctor` должна появиться
строка `Workspace verified: tmpfs`. При дисковой рабочей папке новый сканер останавливается до
получения задания. Если запрещён swap, проверьте его настройки на узлах с администратором.

| Параметр | По умолчанию | Что ограничивает |
| --- | --- | --- |
| `scanner.parallel` | 1 | Одновременно обрабатываемые сборки |
| `scanner.maxArtifactMiB` | 512 | Размер JAR или суммы выбранных файлов classpath за одну попытку |
| `scanner.scratchSize` | 640Mi | Общий размер tmpfs в поде, включая манифест и служебные файлы |
| `scanner.resources.requests.memory` | 1Gi | Память для планирования пода |
| `scanner.resources.limits.memory` | 1536Mi | Общая память, включая tmpfs и процессы |

Для размера тома и лимита памяти используйте целые Mi или Gi. Чарт закладывает на каждый поток
размер артефакта плюс 64 МиБ в tmpfs и ещё 768 МиБ для процессов. Для двух потоков с тем же
лимитом артефакта подойдут `1280Mi` и `3Gi` соответственно. Начните с одного потока.
При превышении лимита входных данных проверьте строку `Eyes scan limit exceeded` в логах.
После изменения бюджета повторите неудачные задания. Переключения на диск нет.

Потоковое чтение требует HTTPS-доступа к содержимому слоёв. Для JAR сканер идёт сверху вниз
до нужного слоя. Для classpath читает все слои. Если политика запрещает передачу слоёв, используйте
публикацию из CI по уже собранному артефакту и digest. Оставьте сканирование из реестра выключенным.

```sh
kubectl -n eyes rollout status deployment/eyes-scanner
kubectl -n eyes logs deployment/eyes-scanner -c doctor
kubectl -n eyes logs deployment/eyes-scanner -c scanner --tail=50
```

`doctor` проверяет локальные настройки. Для проверки полного пути в «Автосканировании»
выберите Eyes Scanner (в консоли 0.2.6 — Linux / VM) для стендов. Отключите запуск после публикации,
задайте один поток, один стенд и один JVM-сервис без готового манифеста. Сохраните, дождитесь
контакта с исполнителем и проверьте статус «Готово» для digest работающего пода.
`SOURCE` означает проблему с разрешённым хостом или путём, `DENIED` — отказ в доступе.
После исправления нажмите «Повторить ошибки». Затем снимите фильтры.

Для первого прохода по всем стендам оставьте оба фильтра пустыми. На каждый сервис и digest
без готового манифеста создаётся одна задача для всей установки. Реплики и стенды используют
общий результат. При одном теге и разных digest нужны отдельные результаты. После прохода
маршрут для стендов можно оставить для пропусков CI. В журнале контейнера `scanner` строка
`OK` содержит число прочитанных слоёв, размеры и длительности этапов в миллисекундах.

#### Несколько API Kubernetes

`kubernetes.changeWatch: true` включает подписки на изменения Pod, Service, EndpointSlice,
Deployment, StatefulSet и DaemonSet. Для отдельных ConfigMap укажите
`kubernetes.configMapNames` по namespace. По умолчанию подписки выключены.
Для внешних кластеров согласуйте `list` и `watch` на наблюдаемые ресурсы, для разрешённых
ConfigMap также `get`. Запись в кластер не требуется. Если поток недоступен, остаётся
периодическое чтение. Задать задержку объединения событий и предел потоков позволяют
`kubernetes.changeDebounceMillis` и `kubernetes.changeWatchLimit`.

Локальный кластер включается через `kubernetes.enabled`. Для отдельных кластеров добавьте записи в
`kubernetes.clusters` с ID, HTTPS-адресом, списками пространств имён по стендам и `tokenSecret`.
При необходимости укажите `caSecret` с доверенным сертификатом именно этого кластера. Чарт монтирует
токен и сертификат как файлы. Разрешения удалённого сервера задаются на его стороне.

Для локального кластера `rbac.namespaceLabels` добавляет `get` для конкретных имён пространств,
перечисленных в `kubernetes.stands` и `kubernetes.extraNamespaces`. В `kubernetes.configMapNames`
укажите имена разрешённых ConfigMap для каждого пространства. Чарт выдаёт только `get` по этим именам.
`kubernetes.gatewayApi` и `kubernetes.openShiftRoutes` включают чтение соответствующих API.
`kubernetes.watchList` включает WatchList и последующее наблюдение для Deployments, StatefulSets,
DaemonSets, Services и Ingress. После первого снимка платформа продолжает чтение с сохранённой позиции
`resourceVersion`. При отказе в `watch`, истечении позиции или неполном ответе используется постраничный
`LIST`, после чего платформа запрашивает новую позицию. Кэш ограничен по размеру и хранит только поля,
которые нужны карте и инвентаризации. Разрешённые ConfigMap по-прежнему читаются отдельно при обновлении.

Для отдельных контроллеров включите `kubernetes.istioServiceEntries`, `kubernetes.argoCdApplications`,
`kubernetes.kedaScaledObjects` или `kubernetes.strimziKafka`. Чарт добавляет только `list` на выбранные ресурсы в настроенных локальных
пространствах имён. Для отдельных кластеров это разрешение выдаётся на их стороне.

#### Подтверждения конфигурации

Для каждого подключаемого стенда подготовьте один полный JSON-снимок в ConfigMap пространства имён
релиза. В снимке команда публикует безопасные идентификаторы целей, желаемую ревизию и подтверждения
экземпляров приложения. В `values.yaml` укажите имя ConfigMap и ключ для каждого стенда.

```yaml
configEvidence:
  files:
    - stand: test1
      configMap: eyes-config-test1
      key: snapshot.json
    - stand: test2
      configMap: eyes-config-test2
      key: snapshot.json
```

Допускаются разные ключи одной ConfigMap. Повтор одного стенда Helm отклоняет. Платформа
получает файлы в каталоге `/etc/eyes/config-evidence` только для чтения. При отсутствии ключа
или ConfigMap платформа продолжает работать и сообщает о недоступности снимка этого стенда.
После изменения содержимого kubelet обновляет файлы при следующей синхронизации, а Eyes читает их
при очередном опросе. Обновление содержимого проходит без рестарта Pod.

#### Источник трасс

`traces.provider` выбирает один источник для установки. Jaeger сохраняет `traces.jaegerUrl`.
Для Tempo укажите `traces.tempo.url`, имя tenant и при необходимости `tokenSecret`.
Для Elasticsearch задайте `traces.enabled=true` и `traces.provider=elastic-apm`.
Пример для OpenTelemetry, отправляющего спаны в Elasticsearch напрямую через Collector, без Jaeger и APM Server.

```yaml
traces:
  enabled: true
  provider: elastic-apm
  elasticApm:
    url: https://elastic.example.org:9200
    stream: traces-generic.otel-default
    logStream: logs-generic.otel-default
    stands: [green]
    apiKeySecret:
      name: eyes-elastic-reader
      key: api-key
```

Для ECS укажите в `stream` поток APM или подготовленный алиас. `logStream` необязателен.
Ключу платформы нужен `read` на каждый указанный поток. Ключ приёма оставьте на коллекторе.
`stands` перечисляет дополнительные стенды. Для нативной схемы идентификаторы стендов должны
совпадать с `deployment.environment.name` или `deployment.environment` в ресурсе спана.
Для ECS используется `service.environment`.

Для поиска трасс по UUID запроса в «Сценариях» задайте `traces.elasticApm.correlationField`, например
`labels.correlation_id`. По умолчанию поле пустое. Настройка включает точный поиск по одному полю
спанов и транзакций Elastic APM в выбранном потоке и стенде. Поиск выполняется без учёта регистра.

`traces.samplingRate` задаётся только при известной настроенной доле выборки от 0 до 1.
В консоли её видно рядом с окном наблюдения. При неизвестной доле отсутствие ненаблюдаемого вызова не оценивается. По умолчанию `traces.ignoredRoutes` исключает служебные и OpenAPI/Swagger маршруты (`/actuator`, `/api/platform`, `/v3/api-docs`, `/swagger-ui`, `/swagger-resources`, `/openapi.json`, `/openapi.yaml`).

#### Istio и режим «Трафик»

Если Istio отправляет стандартные HTTP-метрики в Prometheus, включите `traffic.istio.enabled`, укажите
`traffic.istio.url` и точные пространства имён каждого стенда в `traffic.istio.stands`. Для общего
Prometheus нескольких кластеров укажите `cluster` у каждого стенда. Если endpoint требует Bearer-токен,
задайте `traffic.istio.tokenSecret` с именем Secret и ключом. Для этого подключения используется HTTPS,
а корпоративный CA можно передать через `trust`. Сохраните доступ исходящих соединений платформы к выбранному
endpoint в `networkPolicy.platformEgress`. Порог деградации HTTP по p95 задаёт `traffic.httpP95WarningMs`,
по умолчанию `1000` мс.

## Установка

```bash
helm upgrade --install eyes ./eyes-0.2.8.tgz --namespace eyes --create-namespace \
  -f eyes-site.yaml -f images.values.yaml --wait
```

Минимальный шаблон конфигурации лежит рядом в [values-quickstart.yaml](values-quickstart.yaml), а интерактивный генератор — в [INSTALL.html](../../../INSTALL.html).

`values.schema.json` отклоняет до установки неизвестный ключ, образ без дайджеста, пользователя root, пароль в адресе базы и переменную с секретом в `platform.extraEnv`, заданную значением, а не ссылкой на Secret.

## Что делает чарт

- **Автогенерация ключа.** При `scanner.autoGenerateToken: true` отдельная роль и Job находятся в `templates/runner-token.yaml`. Для проверки прав передайте отрендеренный шаблон и digest образа сканера.
- **Права.** Для каждого пространства имён из `kubernetes.stands` и `kubernetes.extraNamespaces` создаются Role и RoleBinding: `get` и `list` на то, что читает платформа (Deployment, StatefulSet, DaemonSet, ReplicaSet, Job, CronJob, HPA, Pod, Service, EndpointSlice, Ingress и NetworkPolicy), с `kubernetes.calico` — ещё политики и наборы Calico. Ресурса `secrets` нет. ClusterRole для глобальных объектов Calico — `rbac.clusterRole`. Этот файл ролей отдаётся службе безопасности: `helm template … --show-only templates/rbac.yaml`.
- **Под.** Не от root (UID — значением), корневая файловая система только для чтения, запись — в тома в памяти, все возможности сняты, seccomp `RuntimeDefault`. Запросы и пределы ресурсов, пробы, бюджет прерываний, разнесение реплик по узлам. Обновление — новая реплика готова раньше, чем уходит старая.
- **Сеть.** NetworkPolicy: платформу достигают только консоль и `networkPolicy.platformFrom`; выходит она только к DNS, к API кластера и туда, что перечислено в `networkPolicy.platformEgress` (база, сервер настроек, трассы, сервисы стендов). Консоль выходит только к платформе.
- **Поток событий** (`/platform/api/platform/events/stream`) идёт без буфера: платформа сама шлёт `X-Accel-Buffering: no`. Контроллер входа, который обрывает тихое соединение (у ingress-nginx — через 60 с), заставляет консоль переподключаться; срок чтения поднимается аннотацией в `ingress.annotations`.
- **Образы** — по дайджесту, с общим префиксом `image.registry`.
- **Корневые сертификаты организации** — `trust.certificates` (PEM) или `trust.configMap`. В закрытой нативной поставке (`platform.nativeImage: true`) сертификаты монтируются напрямую в `/etc/eyes/ca` без init-контейнера; в JVM-сборке (`platform.nativeImage: false`) начальный контейнер собирает из них и корней JDK хранилище без пароля в томе пода.

## Обновление

Миграции базы идут при старте платформы; Flyway держит блокировку, две реплики друг другу не мешают. **Откат чарта базу не откатывает: перед обновлением снимите снимок базы.**
