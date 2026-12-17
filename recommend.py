"""Подбор фильмов и проверка кинотеатров."""

from urllib.parse import urlencode

from catalog import CERTIFICATES, TMDB, ServiceError, request_json
from gbf_tmdb.moods import MOODS, movie_genre_ids

GENRES = {
    "Комедия": "Comedy",
    "Драма": "Drama",
    "Приключения": "Adventure",
    "Фантастика": "Sci-Fi",
    "Семейный": "Family",
    "Триллер": "Thriller",
    "Ужасы": "Horror",
    "Анимация": "Animation",
}
CINEMAS = {
    "Кинопоиск": "kinopoisk.ru",
    "Иви": "ivi.ru",
    "KION": "kion.ru",
    "Okko": "okko.tv",
}
ALIASES = {"kinopoisk": "кинопоиск", "ivi": "иви"}


def fits(movie, genre="", certificate=None):
    """Проверить жанр и возрастную маркировку одного фильма.

    Args:
        movie: Фильм из каталога.
        genre: Обязательный жанр или пустая строка.
        certificate: Максимальная маркировка MPAA или None.

    Returns:
        True, если фильм проходит заданные условия, иначе False.
    """
    has_genre = not genre or genre in movie.genres
    if not certificate:
        return has_genre
    allowed = CERTIFICATES[:CERTIFICATES.index(certificate) + 1]
    return has_genre and movie.certificate in allowed


def rank_movies(catalog, title="", mood="", genre="", certificate=None):
    """Найти фильмы через catalog и упорядочить их по выбранным критериям.

    Args:
        catalog: Объект с методом search.
        title: Запрос по названию.
        mood: Пункт меню настроения.
        genre: Название жанра из меню в формате каталога.
        certificate: Верхняя маркировка или None.

    Returns:
        Список из максимум трёх уникальных подходящих фильмов
        в порядке показа.

    Raises:
        ServiceError: Каталог недоступен или вернул неверные данные.
    """
    profile = MOODS.get(mood)
    genres = (genre,) if genre else (profile.genres if profile else ("",))
    query = title.casefold()
    matches = {}
    for requested_genre in genres:
        for movie in catalog.search(title, requested_genre, certificate):
            if not fits(movie, requested_genre):
                continue
            ids = movie_genre_ids(movie.genres)
            score = profile.calculate_score(ids) if profile else 0
            if profile and not score:
                continue
            titles = (movie.title.casefold(), movie.original_title.casefold())
            exact = bool(query) and query in titles
            priority = (exact, score, movie.rating or 0, movie.votes)
            matches[movie.movie_id] = (movie, priority)
    ranked = sorted(matches.values(), key=lambda entry: entry[1], reverse=True)
    results = []
    for movie, _ in ranked[:12]:
        if certificate and movie.certificate is None:
            movie = catalog.certify(movie)
        if fits(movie, certificate=certificate):
            results.append(movie)
        if len(results) == 3:
            break
    return results


class WatchProviders:
    """Проверяет предложения JustWatch для России через TMDB.

    Attributes:
        headers: Заголовки авторизации или пустой словарь без токена.
        request: Функция HTTP или её подмена в тестах.
    """

    def __init__(self, token="", request=request_json):
        """Настроить проверку площадок.

        Args:
            token: Токен чтения TMDB или пустая строка.
            request: Функция отправки HTTP-запросов.
        """
        self.headers = {"Authorization": f"Bearer {token}"} if token else {}
        self.request = request

    def lookup(self, movie):
        """Найти поддерживаемые площадки для фильма.

        Args:
            movie: Фильм с идентификатором каталога.

        Returns:
            Названия площадок, доступных по данным JustWatch в России.
            Без токена, числового ID или предложений список пуст.

        Raises:
            ServiceError: Запрос завершился ошибкой или ответ некорректен.
        """
        if not self.headers or type(movie.movie_id) is not int:
            return []
        try:
            result = self.request(
                f"{TMDB}/movie/{movie.movie_id}/watch/providers",
                headers=self.headers,
            )
            region = result["results"].get("RU", {})
            names = {
                provider["provider_name"].casefold().removesuffix(" hd")
                for group in ("flatrate", "free", "ads", "rent", "buy")
                for provider in region.get(group, [])
            }
        except (AttributeError, KeyError, TypeError, ValueError):
            raise ServiceError() from None
        names = {ALIASES.get(name, name) for name in names}
        return [name for name in CINEMAS if name.casefold() in names]


def movie_card(movie, providers):
    """Подготовить текст сообщения о фильме.

    Args:
        movie: Фильм для отображения.
        providers: Источник предложений онлайн-кинотеатров.

    Returns:
        Карточка с информацией о фильме и поисковыми ссылками.
    """
    rating = "нет оценки" if movie.rating is None else f"{movie.rating:.1f}/10"
    source = "TMDB" if type(movie.movie_id) is int else "Демо"
    certificate = movie.certificate or "маркировка не указана"
    lines = [
        f"{movie.title[:160]} ({movie.year or 'год неизвестен'})",
        f"{source} · {rating} · {certificate}",
    ]
    if source == "TMDB":
        lines.append(f"https://www.themoviedb.org/movie/{movie.movie_id}")
    try:
        names = providers.lookup(movie)
    except ServiceError:
        lines.append("Проверка площадок временно недоступна.")
    else:
        if names:
            lines.append("Россия, JustWatch через TMDB · " + ", ".join(names))
    lines.append("Ручной поиск по площадкам:")
    for name, domain in CINEMAS.items():
        keywords = f"{movie.title[:65]} {movie.year or ''} site:{domain}"
        query = urlencode({"text": keywords})
        lines.append(f"{name} · https://yandex.ru/search/?{query}")
    return "\n".join(lines)
