# Кино на вечер

Компактная версия Telegram-бота. Он подбирает до трёх фильмов по настроению,
жанру и возрастному ограничению MPAA. Для подбора и поиска по названию
бот использует TMDB.

## Запуск

Нужен Python 3.10 или новее. Установить зависимости и попробовать без ключей:

```bash
python3 -m pip install -r requirements.txt
python3 bot.py --demo
```

Демо показывает сценарий «Уютный вечер → Семейный → PG» на данных из
`data/demo_movies.json`. Для своего JSON-файла укажи путь при запуске:

```bash
python3 bot.py --demo --demo-data "/путь/к/своим фильмам.json"
```

Настроить запуск в Telegram:

1. Создай бота через команду `/newbot` в [BotFather](https://t.me/BotFather).
2. Создай некоммерческое приложение в [настройках TMDB](https://www.themoviedb.org/settings/api)
   и скопируй **API Read Access Token**. Это токен, который отправляется
   в заголовке [Bearer](https://developer.themoviedb.org/docs/authentication-application).

В своём Терминале введи ключи и запусти бота из этой папки:

```zsh
read -rs "TELEGRAM_BOT_TOKEN?Токен Telegram: "
echo
read -rs "TMDB_READ_TOKEN?Токен TMDB: "
echo
export TELEGRAM_BOT_TOKEN TMDB_READ_TOKEN
python3 bot.py
```

После запуска открой своего бота и отправь `/start`.
Команда `/pick` начинает подбор, `/find` ищет фильм по названию,
`/cancel` сбрасывает диалог.

Бот сортирует фильмы по жанровым весам участника, рейтингу TMDB и числу голосов.
При активном возрастном фильтре бот проверяет американскую маркировку кандидатов
через TMDB. Карточка содержит ссылку на TMDB, ручной поиск на Кинопоиске, Иви,
KION и Okko и предложения этих площадок из выдачи JustWatch по России,
если такие сведения доступны. Данные в демо учебные.

## Примеры работы

На изображениях показан вывод работающего бота с локальным демокаталогом.

**Подбор по критериям.** «Уютный вечер → Семейный → PG» возвращает
карточки Up и WALL·E со ссылками для проверки кинотеатров.

![Деморежим бота — подбор фильма по настроению, жанру и возрасту](docs/screenshots/demo-pick.png)

**Поиск по названию.** Команда `/find` и запрос `Inception` возвращают
карточку фильма с годом, рейтингом и возрастной маркировкой.

![Деморежим бота — поиск фильма Inception](docs/screenshots/demo-search.png)

## Источники данных

<a href="https://www.themoviedb.org"><img width="120" alt="TMDB" src="https://www.themoviedb.org/assets/v4/logos/v2/blue_short-8e7b30f73a4020692ccca9c88bafe5dcb6f8a62a4c6bc55cd9ba82bb2cd95f6c.svg"></a>

This product uses the TMDB API but is not endorsed or certified by TMDB.
[Данные о площадках от JustWatch через TMDB](https://developer.themoviedb.org/reference/movie-watch-providers).
В Telegram источники можно посмотреть командой `/about`.

## Файлы

- `bot.py` — диалог, запросы Telegram и запуск демо.
- `catalog.py` — HTTP, поиск кандидатов TMDB и проверка маркировки.
- `recommend.py` — фильтры, порядок карточек и площадки.
- `gbf_tmdb/moods.py` — ранее подключённая часть участника с профилями
  настроений. Файл перенесён в компактный вариант без правок.
- `tests/` — проверки рабочих функций. Сетевые ответы в тестах подменяются.

## Проверки и документация

```bash
python3 -m pip install -r requirements.txt
pytest
python3 docs/build.py
```

Можно открыть HTML-документацию к [боту](docs/bot.html),
[каталогу](docs/catalog.html), [подбору](docs/recommend.html) и
[модулю настроений](docs/gbf_tmdb.moods.html).
