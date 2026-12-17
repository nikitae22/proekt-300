"""Диалог в Telegram и запуск демо."""

import argparse
import json
import os
import sys
import time
from pathlib import Path

from catalog import (
    CERTIFICATES, TmdbCatalog, ServiceError, parse_movie, request_json,
)
from recommend import (
    GENRES, MOODS, WatchProviders, fits, movie_card, rank_movies,
)

PICK = "Подобрать фильм"
FIND = "Поиск по названию"
ANY = "Любой вариант"
MENU = (PICK, FIND)
COMMANDS = {PICK: "/pick", FIND: "/find"}
ABOUT = (
    "Данные о фильмах предоставлены TMDB.\n"
    "This product uses the TMDB API but is not endorsed "
    "or certified by TMDB.\n"
    "https://www.themoviedb.org"
)
QUESTIONS = (
    ("Какое у тебя настроение?", (*MOODS, ANY)),
    ("Какой жанр выбираем?", (*GENRES, ANY)),
    ("Максимальная возрастная маркировка MPAA?", (*CERTIFICATES, ANY)),
)
DEMO_DATA = Path(__file__).parent / "data" / "demo_movies.json"


class MovieBot:
    """Обрабатывает сообщения независимо от способа доставки.

    Attributes:
        catalog: Каталог фильмов с методами поиска и проверки маркировки.
        providers: Источник данных о площадках.
        answers: Состояния по ID чата. Список хранит ответы подбора,
            а None означает, что бот ждёт название фильма.
    """

    def __init__(self, catalog, providers):
        """Подключить источники данных и начать с пустых диалогов.

        Args:
            catalog: Каталог фильмов.
            providers: Сервис проверки площадок.
        """
        self.catalog = catalog
        self.providers = providers
        self.answers = {}

    def handle(self, chat_id, text):
        """Обработать команду или очередной ответ пользователя.

        Args:
            chat_id: Идентификатор личного чата.
            text: Входящий текст сообщения или текстовой кнопки.

        Returns:
            Пара из списка сообщений и кортежа подписей кнопок.
            Пустой кортеж скрывает клавиатуру.
        """
        text = text.strip()
        command = text.partition("@")[0] if text.startswith("/") else text
        command = COMMANDS.get(command, command)
        if command == "/about":
            return [ABOUT], MENU
        if command in ("/start", "/help", "/cancel"):
            self.answers.pop(chat_id, None)
        if command == "/pick":
            self.answers[chat_id] = []
            question, options = QUESTIONS[0]
            return [question], options
        if command == "/find":
            self.answers[chat_id] = None
            return ["Напиши название фильма, например Inception."], ()
        if chat_id not in self.answers:
            return ["Выбери действие."], MENU

        answers = self.answers[chat_id]
        options = QUESTIONS[len(answers)][1] if answers is not None else ()
        try:
            if answers is None:
                if not 1 <= len(text) <= 120 or text.startswith("/"):
                    raise ValueError("Введи название от 1 до 120 символов.")
            elif text not in options:
                raise ValueError("Выбери один из вариантов.")
        except ValueError as error:
            return [str(error)], options

        if answers is None:
            filters = {"title": text}
        else:
            answers.append("" if text == ANY else text)
            if len(answers) < len(QUESTIONS):
                question, options = QUESTIONS[len(answers)]
                return [question], options
            mood, genre, age = answers
            filters = {"mood": mood, "genre": GENRES.get(genre, ""),
                       "certificate": age or None}
        self.answers.pop(chat_id)
        try:
            movies = rank_movies(self.catalog, **filters)
        except ServiceError as error:
            if error.status in (401, 403):
                return ["TMDB не принял токен. Проверь TMDB_READ_TOKEN."], MENU
            return ["Поиск TMDB временно недоступен."], MENU
        cards = [movie_card(movie, self.providers) for movie in movies]
        return cards or ["Фильмы не найдены. Попробуй изменить запрос."], MENU


def poll(token, bot, request=request_json):
    """Получать личные сообщения через long polling и отправлять ответы.

    Args:
        token: Токен бота Telegram.
        bot: Обработчик диалога с методом handle.
        request: Функция HTTP или её подмена в тестах.

    Raises:
        ServiceError: Telegram вернул ошибку, при которой цикл прекращается.
        KeyboardInterrupt: Пользователь остановил процесс через Ctrl+C.
    """
    base = f"https://api.telegram.org/bot{token}/"
    offset = 0
    while True:
        receiving = True
        try:
            updates = request(base + "getUpdates", timeout=40, body={
                "offset": offset, "timeout": 25, "allowed_updates": ["message"]
            })
            items = updates.get("result")
            if not updates.get("ok") or not isinstance(items, list):
                raise ServiceError(updates.get("error_code"))
            receiving = False
            for update in items:
                offset = update["update_id"] + 1
                message = update.get("message", {})
                chat = message.get("chat", {})
                if chat.get("type") != "private" or "text" not in message:
                    continue
                replies, choices = bot.handle(chat["id"], message["text"])
                buttons = [[{"text": label}] for label in choices]
                keyboard = {"keyboard": buttons, "resize_keyboard": True}
                if not buttons:
                    keyboard = {"remove_keyboard": True}
                for reply in replies:
                    request(base + "sendMessage", body={
                        "chat_id": chat["id"], "text": reply,
                        "reply_markup": keyboard,
                        "link_preview_options": {"is_disabled": True},
                    })
        except ServiceError as error:
            fatal = (400, 401, 403, 404, 409) if receiving else (401, 404, 409)
            if error.status in fatal:
                raise
            action = "получении" if receiving else "отправке"
            print(f"Ошибка при {action} сообщений: {error}", file=sys.stderr)
            time.sleep(5)


class DemoCatalog:
    """Использует локальный каталог вместо сетевых запросов.

    Attributes:
        movies: Список фильмов, прочитанных из демофайла.
    """

    def __init__(self, path):
        """Загрузить локальные записи.

        Args:
            path: Путь к JSON-файлу в кодировке UTF-8.

        Raises:
            OSError: Файл не удалось открыть или прочитать.
            ValueError: Файл содержит неверный JSON или записи фильмов.
        """
        rows = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(rows, list):
            raise ValueError("Ожидался JSON-массив фильмов.")
        self.movies = [parse_movie(row) for row in rows]
        if None in self.movies:
            raise ValueError("В демокаталоге есть неверная запись.")

    def search(self, title="", genre="", certificate=None):
        """Найти фильмы в локальном каталоге.

        Args:
            title: Необязательная часть названия.
            genre: Название жанра или пустая строка.
            certificate: Максимальная маркировка MPAA или None.

        Returns:
            Список подходящих фильмов.
        """
        return [movie for movie in self.movies
                if title.casefold() in movie.title.casefold()
                and fits(movie, genre, certificate)]

    def certify(self, movie):
        """Взять фильм с уже загруженными из файла данными.

        Args:
            movie: Фильм из локального каталога.

        Returns:
            Тот же фильм с исходной маркировкой, если она указана.
        """
        return movie


def main(argv=None):
    """Запустить демонстрацию или Telegram-бота.

    Args:
        argv: Аргументы запуска или None, чтобы прочитать их из консоли.

    Returns:
        0 при успешном завершении и 2 при обработанной ошибке запуска.
    """
    parser = argparse.ArgumentParser(description="Кино на вечер")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument(
        "--demo-data", type=Path, default=DEMO_DATA,
        help="путь к JSON-каталогу для режима --demo",
    )
    args = parser.parse_args(argv)
    try:
        if args.demo:
            bot = MovieBot(DemoCatalog(args.demo_data), WatchProviders())
            for text in ("/start", PICK, "Уютный вечер", "Семейный", "PG"):
                replies, choices = bot.handle(1, text)
                print(f"\nТы: {text}", *replies, " | ".join(choices), sep="\n")
            return 0
        token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        tmdb_token = os.environ.get("TMDB_READ_TOKEN", "").strip()
        if not token or not tmdb_token:
            raise ValueError("Укажи TELEGRAM_BOT_TOKEN и TMDB_READ_TOKEN.")
        providers = WatchProviders(tmdb_token)
        print("Бот запущен. Для выхода нажми Ctrl+C.")
        poll(token, MovieBot(TmdbCatalog(tmdb_token), providers))
    except (OSError, ValueError, ServiceError) as error:
        print(f"Ошибка запуска · {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nБот остановлен.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
