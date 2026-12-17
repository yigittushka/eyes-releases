# Автосканирование на стендах и после публикации образов

Откройте **Подключения → Источники → Автосканирование** под учётной записью с правом `CONNECTIONS_MANAGE`. Режим при установке выключен. Выдача заданий возможна только после настройки раннера. Текущий прогресс доступен с правом `VIEW`.

В офлайн-мастере `INSTALL.html` можно заранее выбрать два режима и общий лимит потоков. В «Автосканирование → Настроить» нажмите «Загрузить план», выберите `eyes-scan-plan.json`, проверьте значения и сохраните их. Без файла те же настройки доступны вручную, в том числе после установки. Файл не содержит ключей и адресов.

## Как проходит первый запуск и обновление

```text
1   Eyes ── LIST / WATCH ──► Kubernetes API
2   Eyes ◄── снимок стенда и фактические imageID работающих Pod
3   Eyes ──► каталог манифестов и очередь PostgreSQL
             ├─ есть точная версия ──────────────────────┐
             └─ нет ─► ожидание CI, затем задание         │
4а  Eyes ── POST при наличии работы ──► Jenkins ─► drain  │
4б  Linux / VM ── listen ──► Eyes (исходящий запрос)      │
5   Раннер ── claim ──► Eyes ──► сервис, образ и digest   │
6   Раннер ──► реестр или хранилище JAR ──► JVM reader   │
7   Раннер ── complete ──► каталог Eyes ──────────────────┤
8   Eyes ──► сверка с работающей версией ──► карта       │
    Консоль ◄── прогресс выбранного стенда ◄──────────────┘
```

В настройках независимо выбираются исполнители для развёрнутых сервисов без манифеста и для событий после публикации образа. Оба используют общий лимит и одну очередь. Раннеру не нужны kubeconfig, права на создание Pod или Job, Docker daemon и доступ к БД. Токен публикации CI не даёт прав на получение заданий. При чистой установке готовых файлов Eyes в реестре не предполагается.

| На стендах без манифеста | После публикации образа | Что настроить |
| --- | --- | --- |
| Linux / VM | Linux / VM | Один постоянно запущенный `eyes-runner listen`. Jenkins не нужен. |
| Jenkins | Jenkins | Одна параметризованная джоба для потока заданий. Запуск по требованию. |
| Jenkins | Linux / VM | Пропуски на стендах обрабатывает Jenkins, уведомления о свежих образах получает VM. |
| Linux / VM | Jenkins | VM закрывает пропуски на стендах, Jenkins обрабатывает свежие образы. |
| Linux / VM или Jenkins | Выключено | Обычный `publish-build` в CI или сканирование при обнаружении в Kubernetes. |
| Выключено | Linux / VM или Jenkins | Только уведомления о сборках. Пропущенные события автоматически не восстанавливаются при деплое. |

## Новые сборки без Jenkins

```text
1. Сборочная система загружает образ в реестр и получает его digest.
2. Уведомитель реестра или шаг после push → POST /api/platform/scans/builds.
3. Eyes проверяет сервис, digest и наличие готового манифеста.
4. VM уже ждёт задание → читает артефакт → сканирует JAR → возвращает манифест.
5. Eyes сохраняет результат в каталоге. На стенде по-прежнему видна прежняя версия.
6. Kubernetes подтверждает новый digest → Eyes связывает готовую сборку со стендом.
```

Один раз настройте отправку следующего JSON после успешного push. Ключ для отправителя — выделенный `EYES_SCAN_EVENT_TOKEN`, заданный на бэкенде как секрет, либо выпущенный в консоли токен публикации CI/CD. Выделенный ключ даёт только возможность сообщить о сборке. В параметрах авторизации раннера используется другой ключ.

```sh
# Имена переменных подставляет обработчик события push. DIGEST содержит sha256: и 64 hex-символа.
jq -n --arg service "$SERVICE" --arg image "$IMAGE" --arg imageDigest "$DIGEST" \
  '{service:$service,image:$image,imageDigest:$imageDigest}' |
  curl --fail-with-body --silent --show-error --retry 3 --max-time 20 \
    -H "Authorization: Bearer $EYES_SCAN_EVENT_TOKEN" -H 'Content-Type: application/json' \
    --data-binary @- "$EYES_PLATFORM_URL/api/platform/scans/builds"
```

Например, `SERVICE=orders`, `IMAGE=registry.example.org/shop/backend/orders:dev`. Digest передаётся отдельно и относится к опубликованному образу нужной платформы. Имена должны совпадать с сервисами Eyes. Выключите трассировку команд в CI, храните ключ в секретах. Если формат исходящего вебхука у реестра фиксирован, понадобится преобразование полей или шаг в общей сборочной системе. Eyes не опрашивает каталог тегов. Если до деплоя нет источника событий, включите первый столбец таблицы для автоподхвата после выкладки.

Ответ 202 сообщает о приёме события и текущем состоянии. Повтор той же пары сервис + digest не создаёт вторую работу. Для уведомления задание доступно сразу. Если в это время приходит подтверждение из Kubernetes, оно использует ту же запись. При совпадении приоритет у выбранного исполнителя новых сборок, уже запущенная попытка может завершиться. Фильтр сервисов общий. Фильтр стендов действует только при обходе Kubernetes. Для контроля откройте настройки автосканирования — там отображаются до 30 уведомлений за 14 дней с приоритетом ошибок. После изменения настроек можно повторить неудачные попытки. Истечение истории уведомлений не удаляет манифест из каталога.

| Что произошло | Как поступает Eyes |
| --- | --- |
| Поднялась ещё одна реплика с тем же digest | Обновляет состояние стенда. Один сервис и digest дают одно задание на все стенды. |
| У тега dev изменился digest или установлен старый релиз | Ищет точный digest. Если записи нет, ждёт CI, затем выдаёт задание автоматически. При откате готовое переиспользуется. |
| В трафике A и B | Один сегмент сервиса, две строки сборок. Готовность требует обеих. Карта использует подтверждённые манифесты обслуживающих ревизий. Если одной сборки не хватает, проверьте её digest в списке. Последняя публикация сама по себе не определяет работающую версию. |
| Изменились ConfigMap, адреса, ветка настроек, число реплик | Перечитывает Kubernetes. При прежнем digest новый скан кода не нужен. Изменение ConfigMap само по себе не доказывает перезагрузку приложения. |
| Для работающей версии не известен digest | Видно «Нет digest». По изменяемому тегу раннер образ не скачивает. |
| Сервис удалён или масштабирован до нуля | После полного чтения уходит из активного прогресса. История и каталог сохраняются. У других стендов собственные цели. |
| Снимок потерял актуальность или неполон | Новые задания по нему не выдаются. Предыдущий результат не считается подтверждением удаления. |
| CI опередил раннер | При следующей сверке задание закрывается. Устаревший ответ не перезаписывает готовый манифест. |

Сегменты показывают покрытие манифестами. Это не проверка работоспособности приложений. Список «Сервисы» показывает digest и состояние каждой версии, журнал хранит последние события. Свёрнутый индикатор меняет счётчик при смене стенда.

## Подготовка исполнителя

1. Выберите способ поставки исполнителя:
   - **Контейнер `eyes-scanner:0.2.3` из внутреннего OCI-реестра (рекомендуется):** distroless-образ (`USER 10001:10001`, без shell) уже содержит `eyes-runner`, нативный `eyes-reader-jvm` и подхват корпоративных CA из `/etc/eyes/ca`. Ставить Python и копировать бинарники в ОС не требуется.
   - **Bare-metal Linux / VM без контейнера:** установите Python 3.11+ и два исполняемых файла `/opt/eyes/bin/eyes-runner` и `/opt/eyes/bin/eyes-reader-jvm` из архива поставки (либо JVM-дистрибутив reader с Java 21 и его каталогом `lib`, указав полный путь к launcher в поле `reader`).
2. Создайте защищённый файл источников (`sources`). Права на чтение предоставьте только пользователю раннера (в контейнере — UID/GID `10001` либо `fsGroup: 10001` в Kubernetes). Ключом в `registries` служит имя хоста из поля `image`, включая порт. Только явно перечисленные адреса и пути доступны раннеру.
3. Выпустите ключ раннера в консоли и сохраните его сразу. Альтернатива для оператора — задать в окружении бэкенда секрет `EYES_SCAN_RUNNER_TOKEN`. Управление из консоли в таком случае отключено. Замена или отзыв выданного ключа отменяет старые задания в работе и возвращает их в очередь.
4. Запустите один из вариантов исполнителя ниже, выберите режим в консоли и нажмите «Сохранить». При смене режима уже принятые задания могут завершиться. При необходимости отзовите старый ключ.

Пример файла источников `sources` (подходит для контейнера `eyes-scanner` и для установки в один каталог `/opt/eyes/bin/`):

```json
{
  "maxMiB": 512,
  "javaOpts": "-Xmx384m -XX:ActiveProcessorCount=2",
  "registries": {
    "registry.example.org": {
      "url": "https://registry.example.org",
      "repositories": ["payments", "shop/backend"],
      "authorization": "Bearer REPLACE_FROM_SECRET_STORE",
      "jarPath": "app/service.jar",
      "paths": { "orders": "opt/app/orders.jar" }
    }
  }
}
```

> **Поля `reader` и `workDir`:** по умолчанию `eyes-runner` ищет `eyes-reader-jvm` в своём же каталоге (`/opt/eyes/readers/eyes-reader-jvm` внутри контейнера `eyes-scanner`, `/opt/eyes/bin/eyes-reader-jvm` на bare-metal) и создаёт приватную рабочую папку `0700` в `/tmp/eyes-runner-<uid>`. В контейнере `eyes-scanner:0.2.3` **не задавайте** `"reader": "/opt/eyes/bin/eyes-reader-jvm"` и `"workDir": "/var/lib/eyes-runner"` — оставьте их по умолчанию (для bare-metal systemd со службой `eyes-cleanup.timer` добавьте `"workDir": "/var/lib/eyes-runner"`).

Если хранилище публичное, уберите `authorization`. Работают фиксированные заголовки `Basic` или `Bearer`. Выдачу краткоживущих токенов, внешние редиректы, нестандартные TLS-прокси и аутентификацию с challenge нужно согласовать с вашей инфраструктурой. TLS проверяется. HTTP разрешён только на `127.0.0.1` для тестов. В контейнере `eyes-scanner` корпоративные CA достаточно смонтировать в `/etc/eyes/ca` (`*.pem` / `*.crt`); на хосте их также можно передать через `SSL_CERT_FILE`.

Раннер проверяет SHA-256 OCI manifest и каждого загруженного слоя. Проходит сверху вниз до указанного JAR, учитывает whiteout и непрозрачные каталоги, не исполняет код образа. Верхний слой может содержать настройки или агент, поэтому принадлежность слоя нельзя определять по его номеру. В худшем случае нужно прочитать все слои. Поддерживаются одиночные OCI/Docker v2 image manifest, tar и gzip. Для image index нужен digest конкретной платформы. Отдельные Java-классы, нестандартная раскладка без готового JAR, zstd и другие рантаймы требуют другого адаптера. Внешние настройки и подключённые тома остаются в контуре наблюдения Kubernetes.

Если в Artifactory уже есть доверенная привязка, в настройках реестра задайте `"artifacts": "https://artifacts.example.org/verified"`. Вместо OCI раннер читает из `<artifacts>/<repository>/<64 hex digest>/` два файла — `artifact.json` с полями `service`, `imageDigest`, `jarDigest` (оба digest с префиксом `sha256:`) и `app.jar`. Проверяется привязка и SHA-256 содержимого. Выбирайте этот путь только для хранилища с контролем записи. Для OCI эти дополнительные файлы не нужны.

### Что остаётся после получения манифеста

На VM и на агенте Jenkins программа `eyes-runner` создаёт отдельную папку `eyes-scan-…` для каждой попытки. В неё попадают загружаемые слои, JAR и `manifest.json`. Папка удаляется при выходе из обработки, включая отказ приёмки, тайм-аут и потерю аренды. Агенту не нужно архивировать JAR или JSON. Конфигурация, ключ раннера, записи каталога Eyes и журнал заданий сохраняются отдельно. Для самостоятельной публикации из CI срок хранения артефактов задаёт сам пайплайн.

Для проверки задайте отдельный `workDir` в файле источников. После завершения заданий проверьте папку на машине исполнителя. Для пути из примера выполните

```sh
sudo find /var/lib/eyes-runner -mindepth 1 -maxdepth 1 -type d -name 'eyes-scan-*' -print
```

Пустой вывод после завершения всех попыток означает, что временных папок в этом каталоге нет. Во время работы папка нужна раннеру. Раннер проверяет остатки в своём рабочем каталоге при запуске и затем раз в минуту в цикле выдачи. После SIGKILL или перезагрузки он удаляет только собственные каталоги с маркером, правами 0700 и свободной блокировкой. Работающий дочерний сканер удерживает блокировку. Маркер удаляется после файлов задания. Если процесс остановлен во время очистки, следующий запуск сможет удалить оставшиеся файлы. При остановке между удалением маркера и удалением каталога может остаться пустая папка. На постоянном агенте Jenkins включите отдельную очистку с правами пользователя агента. Без неё остатки подберёт следующий запуск на том же диске. Для одноразовых агентов задайте удаление рабочего диска вместе с агентом. Используйте локальную файловую систему с поддержкой flock. Раннер сохраняет папки без маркера и файлы вне своего рабочего каталога. При смене временного каталога укажите прежний путь явно, чтобы проверить оставшиеся задания. Перед ручной очисткой остановите выдачу, дождитесь завершения активных задач на этом агенте и проверьте владельца каждой оставшейся папки.

### Очистка без нового задания

На Linux можно запустить `/opt/eyes/bin/eyes-runner cleanup --work-dir /var/lib/eyes-runner` от имени владельца закрытого каталога. Токен, исходники и доступ к сети не нужны. Команда не удаляет файлы работающих задач или каталоги без маркера.

Для автоматической очистки после загрузки машины и затем каждые пять минут установите [eyes-cleanup.service](readers/ci/eyes-cleanup.service) и [eyes-cleanup.timer](readers/ci/eyes-cleanup.timer). В примере ниже они ставятся вместе с раннером. Для другого пути или пользователя Jenkins замените `User`, `Group`, `ReadWritePaths` и аргумент `--work-dir` в службе. Убедитесь, что `workDir` агента указывает на тот же постоянный каталог с правами 0700. Если он находится в домашнем каталоге, учтите ограничение `ProtectHome`. Проверить работу можно через `systemctl list-timers eyes-cleanup.timer` и `journalctl -u eyes-cleanup.service`. При отключённом диске или выключенной машине очистка ждёт восстановления.

### Контейнер `eyes-scanner` (Docker на ВМ или Kubernetes Deployment)

В консоли выберите исполнитель **Linux / VM** (режим `listen` работает идентично в контейнере на ВМ и в поде Kubernetes — исходящим long-poll HTTPS к Eyes без входящих портов).

**Вариант А — Docker на ВМ (без установки Python и бинарников на хост):**

Убедитесь, что файл `sources.json` доступен на чтение группе/пользователю `10001` контейнера (`chown root:10001 /etc/eyes/sources.json && chmod 0640 /etc/eyes/sources.json`), а для `/tmp` выделено место под скачиваемые слои образов (не менее `2g` при `--parallel 2` и `maxMiB: 512`, либо диск хоста `-v /var/lib/eyes-runner:/tmp`):

```sh
docker run -d --name eyes-runner --restart unless-stopped \
  --read-only --tmpfs /tmp:size=2g,mode=1777 \
  -v /etc/eyes/ca:/etc/eyes/ca:ro \
  -v /etc/eyes/sources.json:/etc/eyes/sources:ro \
  -e EYES_PLATFORM_URL="https://eyes.example.org/platform" \
  -e EYES_RUNNER_TOKEN="<ключ-раннера-из-консоли>" \
  registry-mirror.example.org/eyes/eyes-scanner:0.2.3 \
  listen --parallel 2
```

**Вариант Б — Kubernetes `Deployment` в кластере (Pod Security `Restricted`):**

Создайте `Secret` `eyes-runner` с ключами `runner-token` и `sources` (JSON без `reader` и `workDir`) и разверните 1 реплику с дисковым `emptyDir` под `/tmp`:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: eyes-runner
  namespace: eyes
spec:
  replicas: 1
  selector:
    matchLabels:
      app.kubernetes.io/name: eyes-runner
  template:
    metadata:
      labels:
        app.kubernetes.io/name: eyes-runner
    spec:
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        runAsGroup: 10001
        fsGroup: 10001
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: runner
          image: registry-mirror.example.org/eyes/eyes-scanner@sha256:<digest-из-реестра>
          args: ["listen", "--parallel", "2"]
          env:
            - name: EYES_PLATFORM_URL
              value: "https://eyes.example.org/platform"
            - name: CREDENTIALS_DIRECTORY
              value: "/etc/eyes/creds"
          resources:
            requests:
              cpu: 250m
              memory: 512Mi
            limits:
              cpu: "2"
              memory: 1536Mi
          securityContext:
            runAsNonRoot: true
            runAsUser: 10001
            runAsGroup: 10001
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities:
              drop: ["ALL"]
            seccompProfile:
              type: RuntimeDefault
          volumeMounts:
            - name: tmp
              mountPath: /tmp
            - name: runner-creds
              mountPath: /etc/eyes/creds
              readOnly: true
            - name: corp-ca
              mountPath: /etc/eyes/ca
              readOnly: true
      volumes:
        - name: tmp
          emptyDir:
            sizeLimit: 4Gi
        - name: runner-creds
          secret:
            secretName: eyes-runner
            defaultMode: 0440
        - name: corp-ca
          configMap:
            name: corp-root-ca
            optional: true
```

*(Если в namespace включена `NetworkPolicy`, разрешите поду `eyes-runner` исходящий HTTPS до Ingress/консоли Eyes и до внутреннего OCI-реестра.)*

### Linux / VM (bare-metal systemd из архива)

Создайте системного пользователя и группу `eyes-runner`. Положите [unit systemd](readers/ci/eyes-runner.service) в `/etc/systemd/system/eyes-runner.service`, ключ и файл источников — в `/etc/eyes/runner-token` и `/etc/eyes/sources`. В unit задайте `EYES_PLATFORM_URL`. Через консольный reverse proxy это обычно `https://eyes.example.org/platform`, напрямую — базовый адрес бэкенда без `/api/platform`. Служба создаёт закрытый каталог `/var/lib/eyes-runner` для `workDir` из примера.

Для нативного комплекта Linux выполните из корня распакованной поставки следующие команды. Подготовьте отдельно защищённые файлы `/secure/eyes/runner-token` и `/secure/eyes/sources`. В первом хранится ключ из консоли, во втором — JSON из примера выше с адресом вашего реестра. Если служба уже настроена, сохраните действующие параметры и меняйте только нужные файлы.

```sh
getent group eyes-runner >/dev/null || sudo groupadd --system eyes-runner
id -u eyes-runner >/dev/null 2>&1 || sudo useradd --system --gid eyes-runner \
  --home-dir /var/lib/eyes-runner --shell /usr/sbin/nologin eyes-runner
sudo install -d -m 0755 /opt/eyes/bin
sudo install -m 0755 readers/eyes-runner /opt/eyes/bin/
if [ -d readers/eyes-reader-jvm ]; then
  # JVM-дистрибутив требует Java 21. Сохраните bin и lib рядом.
  sudo install -d -m 0755 /opt/eyes/lib
  sudo install -m 0644 readers/eyes-reader-jvm/lib/*.jar /opt/eyes/lib/
  sudo install -m 0755 readers/eyes-reader-jvm/bin/eyes-reader-jvm /opt/eyes/bin/
else
  sudo install -m 0755 readers/eyes-reader-jvm /opt/eyes/bin/
fi
sudo install -d -m 0700 /etc/eyes
sudo install -m 0600 /secure/eyes/runner-token /secure/eyes/sources /etc/eyes/
sudo install -m 0644 readers/ci/eyes-runner.service /etc/systemd/system/eyes-runner.service
sudo install -d -o eyes-runner -g eyes-runner -m 0700 /var/lib/eyes-runner
sudo install -m 0644 readers/ci/eyes-cleanup.service readers/ci/eyes-cleanup.timer /etc/systemd/system/
# Замените адрес примера на HTTPS-адрес своей консоли с окончанием /platform.
sudoedit /etc/systemd/system/eyes-runner.service
sudo systemctl daemon-reload
sudo systemctl enable --now eyes-runner eyes-cleanup.timer
sudo journalctl -u eyes-runner -f
```

Служба ждёт ответ Eyes до 20 секунд и переподключается. Входящий порт на машине не требуется. Без заданий JVM-сканер не запускается.

### Jenkins

Создайте одну параметризованную Pipeline job по [Jenkinsfile.scan](readers/ci/Jenkinsfile.scan). Сразу объявите строковый параметр DISPATCH_ID, укажите метку агента и адрес Eyes. В Jenkins Credentials положите ключ раннера как Secret text и файл источников как Secret file. Проверьте соответствие идентификаторов в Jenkinsfile. Не запускайте на этом же агенте недоверенные сборки. Если на агенте доступен Docker и образ `eyes-scanner:0.2.3` в корпоративном зеркале, вместо `/opt/eyes/bin/eyes-runner` можно вызывать контейнер:

```sh
docker run --rm --user "$(id -u):$(id -g)" --read-only --tmpfs /tmp:size=2g,mode=1777 \
  -v /etc/eyes/ca:/etc/eyes/ca:ro \
  -v "$EYES_SOURCE_CREDENTIALS:/etc/eyes/sources:ro" \
  -e EYES_PLATFORM_URL="$EYES_PLATFORM_URL" \
  -e EYES_RUNNER_TOKEN="$EYES_RUNNER_TOKEN" \
  registry-mirror.example.org/eyes/eyes-scanner:0.2.3 \
  drain --dispatch-id "$DISPATCH_ID" --parallel 4
```

На бэкенде задайте в окружении или через Helm `platform.extraEnv` следующие переменные. Значение токена подключайте через `valueFrom.secretKeyRef`.

| Переменная | Назначение |
| --- | --- |
| EYES_SCAN_JENKINS_JOB | Фиксированный HTTPS URL джобы, например `https://ci.example.org/job/eyes-scan` |
| EYES_SCAN_JENKINS_USER | Сервисная учётная запись с правами на чтение и запуск этой джобы |
| EYES_SCAN_JENKINS_TOKEN | API token Jenkins для этой записи |
| EYES_SCAN_JENKINS_WAIT_SECONDS | Сколько ждать агента после вызова, по умолчанию 600 секунд |

Eyes вызывает buildWithParameters только при доступной работе. В теле передаётся один DISPATCH_ID. Агент сам забирает задания до опустошения очереди. Время ожидания задайте больше обычной задержки очереди Jenkins. Если ответ потерян, возможна ещё одна запись запуска после таймаута. Старый идентификатор не может получить повторно выданную работу.

## Наблюдение Kubernetes

Включается отдельно при установке. Пример значений Helm

```yaml
kubernetes:
  enabled: true
  stands:
    qa: [shop]
  changeWatch: true
  changeDebounceMillis: 2000
  changeWatchLimit: 128
  configMapNames:
    shop: [runtime]
```

Вне Helm используются `KUBERNETES_CHANGE_WATCH=true`, `KUBERNETES_CHANGE_CONFIGMAPS=shop/runtime`, `KUBERNETES_CHANGE_WATCH_LIMIT`, `KUBERNETES_CHANGE_DEBOUNCE_MILLIS`. Для внешнего кластера права предоставляет владелец его ServiceAccount. Дополнительно к обычному list нужны watch на pods, services, deployments, statefulsets, daemonsets и endpointslices. Для ConfigMap — get/list/watch по resourceNames с фильтром metadata.name. Права на Secrets и создание Job не требуются.

Eyes читает resourceVersion и открывает исходящие потоки метаданных. При серии событий помечает источник стенда для одного повторного чтения. При 410 заново получает версию. При 403, недоступности API или исчерпании лимита остаётся периодическая сверка. Событие удаления не является командой удалить данные. Наблюдение не требует входящих webhook, Kubernetes CronJob или расписания Jenkins. Внутренние таймеры Eyes проверяют доступность источников, состояние очереди и истечение заданий.

## Как проверить, что карточка относится к работающей сборке

В «Подключениях» счётчик «Сборки» показывает, для скольких образов получены манифесты. У одного сервиса во время выкладки может быть несколько образов. Пока очередь расходится с последним чтением Kubernetes, счётчики скрыты. В журнале остаются прошлые попытки.

Если для сервиса нельзя выбрать одну публикацию, запросы одного манифеста, кода, операций и контрактов возвращают `404 NO_MANIFEST`. При смешанной выкладке сверяйте состав подов во вкладке «Обзор». Успешное сканирование новой сборки само по себе не подтверждает её выкладку.

Для одной выбранной публикации сравните поле `manifestDigest` в ответах `/code`, `/uses` и `/contracts` с SHA-256 тела опубликованного манифеста. Digest образа берите из `imageID` пода. Эти два хеша вычисляются по разным данным. Если передать `manifestDigest` вместе с операциями в `POST /api/platform/registry/manifests/{service}/without`, при смене манифеста сервер вернёт `409 MANIFEST_CHANGED`. Перечитайте контракт и выберите операции заново.

## Ограничения и восстановление

- Общая очередь и ключ на установку рассчитаны на одну зону доверия. Фильтры стендов и сервисов управляют областью сканирования и не обеспечивают изоляцию арендаторов.
- В консоли можно выбрать 1, **2** или 4 потока на все стенды. Параметр `--parallel` на машине задаёт дополнительный верхний предел. При первом подключении проверьте свободный диск, скорость реестра, задержку сети и ограничения CPU и памяти. Лимит maxMiB относится к отдельному слою и JAR.
- По умолчанию CI получает 30 секунд. Лимит одной попытки — 900 секунд. Раннер продлевает задание каждые 15 секунд, через 90 секунд без подтверждения работа доступна для восстановления. До трёх повторов с увеличением задержки от 30 секунд. Ошибки прав, неподдерживаемого формата, контрольной суммы или настроек источника требуют исправления и команды «Повторить ошибки».
- После исправления доступа проверьте журнал и время связи. Для остановки выдачи выберите «Выключено». Обычные публикации CI продолжают работать.

## Проверка

```sh
make manifests
./gradlew :platform-service:test --tests '*ScanQueueTest' --tests '*ScanHttpTest' --tests '*KubernetesChangeWatchTest'
python3 -m unittest discover -s ci -p test_eyes_runner.py
python3 -m unittest discover -s deploy/helm/tests -k change_watch
```

Для локальной проверки нужны Java 21, Python 3, Docker и собранные JAR двух сервисов и платформы. Из корня репозитория выполните `make manifests`, затем `./gradlew :platform-service:bootJar` и `python3 lab/scripts/scan-smoke.py`. Для проверки интерфейса также соберите консоль командой `(cd console && npm ci && npm run build)`, установите Playwright для Python и его Chromium. Дополнительная проверка `python3 lab/scripts/scan-smoke.py --live` требует готовый bootJar, доступный локальный Compose-стенд eyes-traces-live и локальные образы postgres:17-alpine и registry:3. Скрипт копирует два JAR для отдельного запуска. Kubernetes и адрес вызова Jenkins в этом сценарии воспроизводятся HTTP-фикстурами. Параметр `--ui` добавляет проверку собранной консоли из `console/dist` с Playwright и Chromium. Снимки сохраняются в `build/reports/scan-smoke`.
