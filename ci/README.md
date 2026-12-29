# Публикация манифеста на выкладке (Jenkins, Ansible, GitLab CI)

Для уже запущенных версий без манифеста и новых образов сразу после публикации см. [Автосканирование через Eyes Scanner в Kubernetes, на ВМ или через Jenkins](../manifest-scanning.md). Для каждого сценария исполнитель выбирается отдельно.

## Как `eyes-runner` выбирает реестр

Для `listen` на ВМ и `drain` в Jenkins задайте тот же режим, что и у платформы. В Helm за это отвечает `scanner.registryMode`. Прямая публикация готового манифеста из CI от выбора реестров не зависит.

- `local` действует по умолчанию. Оставьте один локальный источник правил. Это `EYES_REGISTRY_CONFIG` с путём к `.dockerconfigjson` либо `EYES_SOURCE_CREDENTIALS` с путём к JSON `sources` (по умолчанию `/etc/eyes/sources`). Этот режим нужен для учётных данных, ограничений по путям и перенаправления на настроенные оператором зеркала.
- `EYES_SCAN_REGISTRY_MODE=platform` разрешает анонимную загрузку по HTTPS. В «Подключения → Автосканирование → Реестры» администратор выбирает обнаруженные DNS-имена для всей установки. Разрешение охватывает все доступные анонимно репозитории хоста, включая новые. Явный порт — часть адреса. `registry.example.test` и `registry.example.test:443` выбираются отдельно. При пустом выборе загрузок нет.

Перед переходом ограничьте исходящие соединения исполнителя по сетям и портам. Оставьте доступ к DNS, платформе и нужным реестрам. Одного разрешения TCP/443 на любые адреса недостаточно. Для внутренних реестров разрешены частные подсети. При каждом подключении исполнитель проверяет ответы DNS и отклоняет весь набор, если он содержит недопустимый адрес, включая loopback и link-local. Если ограничить исходящий трафик пока нельзя, оставьте `local`.

Поставьте очередь на паузу и дождитесь завершения работ. Обновите платформу и все исполнители до версий с поддержкой `platform`. Сохраните HTTPS-адрес Eyes, ключ раннера и сертификаты CA. Уберите обе переменные локальных источников и их файлы из монтирований исполнителя. В [примере systemd](eyes-runner.service) замените строку `LoadCredential=sources:…` на `Environment=EYES_SCAN_REGISTRY_MODE=platform`. Для возврата в `local` восстановите один источник и смените режим с обеих сторон при остановленной выдаче.

`eyes-runner doctor` проверяет локальные настройки без сетевых запросов. После применения выбора снимите паузу и проверьте результат реальной работы. В режиме `platform` перед каждой загрузкой раннер сверяет адрес с решением платформы, подтверждает аренду и запрашивает образ по digest. При несовместимости версий или отказе в продлении аренды загрузка не начнётся. После успешного продления отзыв разрешения может подействовать только при следующей проверке аренды. Bearer-обмен допускается только на том же HTTPS-адресе с правом `pull` для конкретного репозитория. Перенаправления запрещены.

## Как проверить сбой автосканирования

После обработки текущих образов выбранных стендов консоль показывает «Обход завершён» или «Обход завершён с ошибками». Поиск и фильтр статуса меняют видимые строки. Итог обхода охватывает весь сохранённый выбор. Если часть стендов ещё не прочитана, итог не показывается.

Включённый план ждёт новые версии. Сборки с окончательной ошибкой не скачиваются заново по таймеру. Кнопка «Повторить сбои плана» возвращает их в очередь. «Отключить план» после подтверждения отменяет задания и выключает оба способа запуска на всех стендах. Полученные манифесты сохраняются.

В «Подключения → Автосканирование» нажмите на имя в колонке «Реестр». В новой вкладке откроется запрос к OCI-манифесту по полному digest из строки. Ссылка использует HTTPS и адрес из инвентаризации. У исполнителя могут быть свои зеркала и права доступа. Браузер не получает учётные данные сканера.

В «Статусе» видны этап и причина последней ошибки. Раскройте код для подсказки. Например, HTTP 404 при чтении манифеста и HTTP 404 при скачивании слоя относятся к разным запросам. Ошибки публикации относятся к API Eyes. Если сервер не ответил или ошибка возникла при разборе образа, HTTP-кода может не быть.

При `INVALID stage=LAYER` поле `detail` различает ошибку дескриптора (`LAYER_DESCRIPTOR`), несовпадение размера (`LAYER_SIZE`) или digest (`LAYER_DIGEST`), ошибку архива tar (`LAYER_ARCHIVE`) или распаковки gzip (`LAYER_COMPRESSION`), превышение лимита сканера (`LAYER_LIMIT`) и нехватку места (`LAYER_STORAGE`). Сканер останавливает автоматические повторы для этой сборки. После устранения причины запустите повтор вручную.

Если манифест JVM превышает 4 МиБ, раннер передаёт `INVALID stage=READER detail=MANIFEST_TOO_LARGE`. Задание блокируется без повторной загрузки образа. Обновляйте раннер и JVM-ридер вместе. При запуске ридера раннер сам задаёт `EYES_READER_PROTOCOL=1` и распознаёт код выхода `65` для этого случая. При обычном запуске CLI сохраняется код `2`.

Если сам исполнитель не может связаться с Eyes, посмотрите строку `Eyes connection failed`. Код `DNS` означает ошибку разрешения имени, `TLS_CERTIFICATE` — проверки сертификата, `TLS` — другую ошибку TLS. Сетевые ошибки различаются по кодам `TIMEOUT`, `CONNECTION_REFUSED`, `CONNECTION_RESET` и `UNREACHABLE`. Если причина неизвестна, остаётся тип исключения. Адреса, текст ответов и параметры запросов в журнал не попадают.

Для новых статусов обновите платформу с миграцией V95, консоль и `eyes-runner`. Старые ошибки сохранят прежний объём данных до следующей попытки. В очереди не сохраняются тело ответа и заголовки реестра.

## Публикация из CI

Читатель кода запускается **без внедрения плагинов, библиотек и агентов в репозитории сервисов** и **без блокирующих проверок на Merge/Pull Request**.

Достаточно одного централизованного шага в общем шаблоне деплоя (Jenkins Shared Library, общая роль Ansible или шаблон GitLab CD): утилита читает собранный артефакт (`--jar` для JVM, `--project` для Python/Go/TypeScript, `--assembly` для .NET) без токена и сразу публикует `manifest.json` за целевым стендом. А в консоли Eyes на Карте (вкладка **«Влияние»** карточки сервиса) в любой момент доступно интерактивное моделирование правок полей, типов и ручек.

## 0. Запуск через OCI-контейнер `eyes-scanner` (без установки бинарников на агент)

Если образ `eyes-scanner:0.2.21` отзеркалирован в корпоративный реестр (внутри distroless-образа уже собраны роутер `eyes-scanner`, `eyes-reader-job.py` и сканеры `jvm`, `go`, `dotnet`, `python`, а сертификаты CA автоматически подхватываются из `/etc/eyes/ca`), любой шаг ниже выполняется одним `docker run`:

```bash
# Публикация манифеста сервиса за стендом (автодетект .jar / .dll / go.mod / pyproject.toml):
docker run --rm --user "$(id -u):$(id -g)" --read-only --tmpfs /tmp:size=256m,mode=1777 \
  -v "$PWD:/work:ro" \
  -v /path/to/corp-ca:/etc/eyes/ca:ro \
  -e EYES_TOKEN \
  registry-mirror.example.test/eyes/eyes-scanner:0.2.21 \
  publish --input /work/build/libs/app.jar \
    --platform https://eyes.example.test/platform \
    --environment test1

# JVM — публикация в каталог сборок по digest образа (привязка к стендам произойдёт автоматически по imageID в Kubernetes):
docker run --rm --user "$(id -u):$(id -g)" --read-only --tmpfs /tmp:size=256m,mode=1777 \
  -v "$PWD:/work:ro" \
  -v /path/to/corp-ca:/etc/eyes/ca:ro \
  -e EYES_TOKEN \
  registry-mirror.example.test/eyes/eyes-scanner:0.2.21 \
  publish-build \
    --jar /work/build/libs/app.jar \
    --platform https://eyes.example.test/platform \
    --image registry-mirror.example.test/team/app:1.2.0 \
    --digest "$IMAGE_DIGEST"
```

*(Для `eyes-reader-job.py` внутри контейнера передайте `job scan` / `job check` / `job publish` с `-v "$PWD:/work"` — тогда `.eyes-reader/` сохранится в рабочем каталоге джобы.)*

## 1. Jenkins (Shared Library / Pipeline выкладки)

Один шаг в общей функции деплоя: `eyes-reader-job.py publish` сам подхватывает `GIT_COMMIT` и `BUILD_ID`, запускает `scan` без доступа к секрету и публикует манифест с `EYES_TOKEN`:

```groovy
withCredentials([string(credentialsId: 'eyes-publish-token', variable: 'EYES_TOKEN')]) {
  withEnv([
    'EYES_PUBLISH=true',
    'EYES_READER_ARGV_JSON=["eyes-reader-jvm"]',
    "EYES_SCAN_ARGS_JSON=[\"--jar\",\"${jarPath}\"]",
    "EYES_PLATFORM_URL=${eyesUrl}",
    "EYES_ENVIRONMENT=${stand}",
    "EYES_IMAGE=${imageDigest}",
    "EYES_SETTINGS_LABEL=${configLabel}"
  ]) {
    sh 'python3 ci/eyes-reader-job.py publish'
  }
}
```

## 2. Сборка отдельно (CI) + выкат через Ansible на стенд

Если `.jar` собирается в CI (Gradle), а на стенды `test1..test10` раскатывает Ansible (у которого на руках уже только имя образа и ветка настроек, без `.jar`):

1. **В общем шаблоне сборки (CI, сразу после `./gradlew bootJar`):** сканер лежит на образе CI-раннера и делает `manifest.json` (~30 КБ) без токенов Eyes:
   ```bash
   eyes-reader-jvm scan --jar build/libs/app.jar --commit "$GIT_COMMIT" --out manifest.json
   ```
   Файл `manifest.json` передаётся как обычный артефакт сборки в джобу выката.

2. **В общей роли деплоя Ansible (один раз на все сервисы):** на Ansible-хосте сканер и Java не нужны — роль отправляет готовый `manifest.json` за целевым стендом и сразу удаляет временный файл:
   ```yaml
   - name: Publish Eyes manifest for stand
     delegate_to: localhost
     no_log: true
     ansible.builtin.uri:
       url: "{{ eyes_platform_url }}/api/platform/registry/manifests?dryRun=false&environment={{ stand }}&image={{ service_image | urlencode }}&settingsLabel={{ spring_cloud_config_label | urlencode }}"
       method: POST
       headers:
         Authorization: "Bearer {{ eyes_publish_token }}"
         Content-Type: "application/json"
       src: "{{ manifest_artifact_path }}"
       status_code: 200

   - name: Remove temporary manifest file
     delegate_to: localhost
     ansible.builtin.file:
       path: "{{ manifest_artifact_path }}"
       state: absent
   ```

## 3. GitLab CI

Можно выполнять всё одним шагом на `deploy` или сканировать артефакт сборки заранее. В примере задание сборки сохраняет `build/libs/app.jar` в артефактах стадии `build`, `eyes-scan` читает его на стадии `test`, а `eyes-publish` получает готовый манифест. Укажите `EYES_PUBLISH=true` для защищённой ветки и передайте защищённую маскируемую переменную `EYES_TOKEN` только в окружение `eyes-publication`. Адрес `EYES_PLATFORM_URL` (например, `https://eyes.example/platform`) задайте защищённой переменной GitLab вне репозитория.

```yaml
include:
  - local: ci/eyes-reader.gitlab.yml

variables:
  EYES_READER_ARGV_JSON: '["eyes-reader-jvm"]'
  EYES_SCAN_ARGS_JSON: '["--jar","build/libs/app.jar"]'
  EYES_ENVIRONMENT: test1

eyes-scan:
  extends: .eyes-reader-scan

eyes-publish:
  extends: .eyes-reader-publish
  needs:
    - job: eyes-scan
      artifacts: true
```

Команда `scan` связывает артефакты с запуском или коммитом сборки. Если CI не передаёт эти сведения автоматически, задайте одинаковые `EYES_RUN_ID` или `EYES_COMMIT` в обоих заданиях. Подготовленные артефакты можно публиковать на несколько стендов. При запуске одним шагом используйте рабочий каталог без артефактов `.eyes-reader` от предыдущей сборки.

### Проверка совместимости в доверенном CI

Для сравнения с целевым стендом замените в примере `.eyes-reader-scan` на `.eyes-reader-check` и запускайте это задание вместе с публикацией только на защищённой ветке вне merge request. Шаблон сначала выполняет `scan` без токенов Eyes. Затем команда `check` отправляет манифест с `dryRun=true`. При успешной проверке задание сохраняет `manifest.json` и `checked.json`. Публикация сверяет контрольную сумму, GitLab pipeline ID, коммит, адрес стенда и выбранную ветку настроек.

* Администратор задаёт на сервере `REGISTRY_CHECK_TOKEN` для проверки совместимости. Используйте отдельное случайное значение из 32–256 символов `A–Z`, `a–z`, `0–9`, `_` и `-`, без префиксов `eyes_pub_` и `eyes_scan_`. Этот ключ даёт доступ только к сравнению. Для публикации требуется собственный токен.
* В GitLab сохраните то же значение в защищённой маскируемой переменной `EYES_CHECK_TOKEN` с областью действия **только** `eyes-check`. Отключите подстановку других переменных и отладочную трассировку. Не передавайте секреты в аргументах, артефактах, кэше, сборке или `scan`. Без `EYES_CHECK_TOKEN` запрос проверки идёт без авторизации. Подстановки `EYES_TOKEN` нет.
* Разрешите выдачу ключа только доверенному заданию на изолированном раннере. Исключите недоверенные MR, форки и произвольные скрипты из репозитория. Защитите сам шаблон, путь `EYES_READER_JOB` (например, `/opt/eyes/readers/ci/eyes-reader-job.py`), `EYES_READER_ARGV_JSON` (например, `["/opt/eyes/readers/eyes-reader-jvm"]`), адрес платформы и настройки доверенных CA от подмены через репозиторий и параметры запуска. Используйте проверенные версии инструментов на раннере вне рабочего дерева. Не разрешайте недоверенным заданиям выбирать окружение `eyes-check`.
* Передавайте ключ только по HTTPS. В CI роутер `eyes-scanner check` сверяет `--platform` с `EYES_PLATFORM_URL`. Для локальной проверки допускается HTTP на loopback. При запуске контейнера передайте имена `-e EYES_CHECK_TOKEN -e EYES_PLATFORM_URL`, оставив значения в окружении доверенного задания.

`EYES_SETTINGS_LABEL` управляет выбором ветки для обоих этапов. Без переменной Eyes наследует ветку предыдущей публикации этого сервиса на стенде. Для первой публикации действует ветка по умолчанию из подключения Config Server. Значение `release/next` выбирает одноимённую ветку. Явно заданная пустая строка возвращает сервис на ветку подключения. В HTTP API `POST /api/platform/registry/manifests` этим вариантам соответствуют отсутствие параметра, `settingsLabel=release%2Fnext` и `settingsLabel=`.

Старый `checked.json` подходит для публикации без `EYES_SETTINGS_LABEL`. Для выбора или сброса ветки нужно повторить `check` с тем же значением, которое получит `publish`. Артефакт этапа `scan` по-прежнему можно публиковать с выбранной при выпуске веткой.

## Аргументы читателей по стекам

* **JVM (Spring Boot / Quarkus / Micronaut):** `EYES_READER_ARGV_JSON: '["eyes-reader-jvm"]'`, `EYES_SCAN_ARGS_JSON: '["--jar","build/libs/app.jar"]'`.
* **Python:** `EYES_READER_ARGV_JSON: '["python3","-m","eyes_reader_python"]'`, `EYES_SCAN_ARGS_JSON: '["--project","."]'`.
* **Go:** `EYES_READER_ARGV_JSON: '["eyes-reader-go"]'`, `EYES_SCAN_ARGS_JSON: '["--project",".","--service","orders","--version","1.4.0"]'`.
* **TypeScript / React:** `EYES_READER_ARGV_JSON: '["eyes-reader-typescript"]'`, `EYES_SCAN_ARGS_JSON: '["--project","tsconfig.json","--service","web-console","--version","1.4.0","--service-kind","frontend","--frontend-actions","eyes-actions.json"]'`. `--service-kind frontend` даёт карточку веб-приложения. `--frontend-actions` добавляет именованные действия с переходом к цепочке вызовов.
* **.NET:** `EYES_READER_ARGV_JSON: '["eyes-reader-dotnet"]'`, `EYES_SCAN_ARGS_JSON: '["--assembly","publish/Orders.dll","--service","orders","--version","1.4.0"]'`.
* **Сервис без читателя (`eyes.yaml`):** `EYES_READER_ARGV_JSON: '["eyes-reader-jvm"]'`, `EYES_SCAN_ARGS_JSON: '["--declared","eyes.yaml"]'`.

Самопроверка скрипта запускается командой `python3 -m unittest discover -s ci -p test_eyes_reader_job.py`.
