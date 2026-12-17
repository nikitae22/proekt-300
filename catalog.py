"""Данные о фильмах и запросы к внешним сервисам."""

import re
from dataclasses import dataclass, replace
from functools import lru_cache

import requests

from gbf_tmdb.moods import GENRE_IDS

CERTIFICATES = ("G", "PG", "PG-13", "R", "NC-17")
TMDB = "https://api.themoviedb.org/3"
GENRE_NAMES = {code: name for name, code in GENRE_IDS.items()}


class ServiceError(Exception):
    """Ошибка запроса или структуры ответа API.

    Attributes:
        status: HTTP-код ответа или None, если код неизвестен.
    """

    def __init__(self, status=None):
        """Создать исключение с понятным текстом.

        Args:
            status: HTTP-код ответа или None при неизвестной причине.
        """
        self.status = status
        super().__init__(f"HTTP {status}" if status else "API недоступен")


@dataclass(frozen=True)
class Movie:
    """Фильм TMDB или локального каталога.

    Attributes:
        movie_id: Числовой ID TMDB или строковый ID локального фильма.
        title: Название, которое отображается в карточке.
        genres: Кортеж названий известных жанров.
        certificate: Маркировка MPAA или None, если она неизвестна.
        year: Год выхода или None.
        rating: Оценка зрителей по десятибалльной шкале или None.
        votes: Число голосов, учитываемое при сортировке.
        original_title: Оригинальное название или пустая строка.
    """

    movie_id: int | str
    title: str
    genres: tuple[str, ...]
    certificate: str | None
    year: int | None
    rating: float | None
    votes: int
    original_title: str = ""


def request_json(url, *, params=None, headers=None, body=None, timeout=15):
    """Выполнить запрос и вернуть словарь из JSON.

    Args:
        url: Адрес.
        params: Параметры GET.
        headers: Заголовки API.
        body: Словарь для POST или None.
        timeout: Сетевой таймаут в секундах.

    Returns:
        Словарь, разобранный из JSON-ответа.

    Raises:
        ServiceError: Сбой HTTP или неверный ответ.
    """
    method = "POST" if body is not None else "GET"
    try:
        response = requests.request(method, url, params=params,
                                    headers=headers, json=body,
                                    timeout=timeout, allow_redirects=False)
        if response.status_code >= 300:
            raise ServiceError(response.status_code)
        result = response.json()
    except requests.RequestException:
        raise ServiceError() from None
    if not isinstance(result, dict):
        raise ServiceError()
    return result


def parse_movie(record):
    """Преобразовать запись из локального демофайла.

    Args:
        record: Сырая запись из JSON.

    Returns:
        Объект Movie либо None, если запись не подходит.
    """
    if not isinstance(record, dict) or record.get("type") != "movie":
        return None
    imdb_id, title = record.get("id"), record.get("title")
    if not isinstance(imdb_id, str) or not re.fullmatch(r"tt[0-9]+", imdb_id):
        return None
    if not isinstance(title, str) or not title.strip():
        return None
    genres, certificate = record.get("genres") or [], record.get("certificate")
    year = record.get("year")
    rating, votes = record.get("rating"), record.get("votes")
    if not isinstance(genres, list):
        return None
    return Movie(
        imdb_id, " ".join(title.split()),
        tuple(genre for genre in genres if isinstance(genre, str)),
        certificate if certificate in CERTIFICATES else None,
        year if type(year) is int else None,
        rating if type(rating) in (int, float) and 0 <= rating <= 10 else None,
        votes if type(votes) is int and votes >= 0 else 0,
    )


def parse_tmdb_movie(record):
    """Преобразовать одну запись из результатов поиска TMDB.

    Args:
        record: Сырая запись из ответа API.

    Returns:
        Объект Movie либо None для записи без корректного ID или названия.
    """
    if not isinstance(record, dict):
        return None
    movie_id, title = record.get("id"), record.get("title")
    if type(movie_id) is not int or movie_id <= 0:
        return None
    if not isinstance(title, str) or not title.strip():
        return None
    date, ids = record.get("release_date"), record.get("genre_ids")
    year = date[:4] if isinstance(date, str) else ""
    ids = ids if isinstance(ids, list) else []
    votes, rating = record.get("vote_count"), record.get("vote_average")
    original = record.get("original_title")
    return Movie(
        movie_id, title.strip(),
        tuple(GENRE_NAMES[code] for code in ids
              if type(code) is int and code in GENRE_NAMES),
        None, int(year) if len(year) == 4 and year.isdecimal() else None,
        rating if type(rating) in (int, float) and 0 <= rating <= 10 else None,
        votes if type(votes) is int and votes >= 0 else 0,
        original if isinstance(original, str) else "",
    )


class TmdbCatalog:
    """Поиск по названию и подбор через TMDB.

    Attributes:
        headers: Заголовки авторизации для запросов.
        request: Функция HTTP или её подмена в тестах.
    """

    def __init__(self, token, request=request_json):
        """Подготовить авторизацию приложения.

        Args:
            token: Токен чтения TMDB.
            request: Функция отправки HTTP-запросов.
        """
        self.headers = {"Authorization": f"Bearer {token}"}
        self.request = request

    def search(self, title="", genre="", certificate=None):
        """Найти фильмы по названию или запросить подбор кандидатов.

        Args:
            title: Текст для поиска по названию или пустая строка.
            genre: Название жанра для подбора или пустая строка.
            certificate: Максимальная маркировка для подбора или None.

        Returns:
            Список фильмов без подтверждённых индивидуальных маркировок.

        Raises:
            ServiceError: Запрос завершился ошибкой или ответ некорректен.
        """
        params = {"language": "ru-RU", "include_adult": "false"}
        endpoint = "/search/movie" if title else "/discover/movie"
        if title:
            params["query"] = title
        else:
            params["with_genres"] = GENRE_IDS.get(genre)
            if certificate:
                params.update(region="US", certification_country="US")
                params["certification.lte"] = certificate
        result = self.request(
            TMDB + endpoint, params=params, headers=self.headers,
        )
        rows = result.get("results")
        if result.get("success") is False or not isinstance(rows, list):
            raise ServiceError()
        movies = [movie for row in rows if (movie := parse_tmdb_movie(row))]
        if rows and not movies:
            raise ServiceError()
        return movies

    @lru_cache(maxsize=256)
    def certify(self, movie):
        """Проверить возрастную маркировку по релизам фильма в США.

        Args:
            movie: Фильм с числовым идентификатором TMDB.

        Returns:
            Копия фильма с самой строгой известной маркировкой США.
            Если подходящих данных нет, поле certificate равно None.

        Raises:
            ServiceError: Запрос завершился ошибкой или ответ некорректен.
        """
        response = self.request(
            f"{TMDB}/movie/{movie.movie_id}/release_dates",
            headers=self.headers,
        )
        try:
            ages = {
                (release.get("certification") or "").strip()
                for country in response["results"]
                if country["iso_3166_1"] == "US"
                for release in country["release_dates"]
            }
        except (AttributeError, KeyError, TypeError):
            raise ServiceError() from None
        known = [age for age in CERTIFICATES if age in ages]
        return replace(movie, certificate=known[-1] if known else None)
