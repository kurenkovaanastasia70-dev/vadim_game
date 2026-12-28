# Публикация `vadim-autonomous-agents`

Имя пакета для `pip`: `vadim-autonomous-agents`. Импорт в Python: `autonomous_agents`. Версия первого выпуска: `0.1.0`.

## Перед первым выпуском

1. Убедиться, что `agent_library/pyproject.toml` и `.github/workflows/publish-pypi.yml` находятся в `main`. Workflow разрешает публикацию только из `main` и запускается вручную.
2. В своём аккаунте на [PyPI](https://pypi.org/manage/account/publishing/) создать **pending Trusted Publisher** для проекта `vadim-autonomous-agents`:
   - Owner: `kurenkovaanastasia70-dev`
   - Repository: `vadim_game`
   - Workflow filename: `publish-pypi.yml`
   - Environment: `pypi`
3. В настройках GitHub репозитория создать environment `pypi` (Settings → Environments). При желании добавить требование подтверждения перед запуском. Секреты и API-токены в репозиторий не добавляются.
4. В GitHub Actions запустить **Publish autonomous agents to PyPI** для `main`. Workflow соберёт `sdist` и `wheel`, затем отправит их на PyPI через короткоживущий токен GitHub.
5. Проверить в новом окружении: `python -m pip install vadim-autonomous-agents==0.1.0` и `python -c "import autonomous_agents; print(autonomous_agents.__file__)"`.

Перед запуском проверьте, что имя пакета ещё свободно. PyPI не позволяет перезаписать уже опубликованную версию: для исправления потребуется повысить номер версии и собрать новый выпуск.

На занятии до публикации можно установить **обычный собранный пакет** из этой папки: `python -m pip install .\agent_library` из корня репозитория. Это уже проверяет использование пакета через `site-packages`; PyPI меняет источник скачивания, а не способ импорта.
