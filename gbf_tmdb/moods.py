"""Модель настроений из gbf_tmdb, адаптированная к выдаче IMDb."""

from dataclasses import dataclass

GENRE_IDS = {
    "Action": 28,
    "Adventure": 12,
    "Animation": 16,
    "Comedy": 35,
    "Crime": 80,
    "Drama": 18,
    "Family": 10751,
    "Fantasy": 14,
    "Horror": 27,
    "Mystery": 9648,
    "Romance": 10749,
    "Sci-Fi": 878,
    "Thriller": 53,
}

# Начало заимствованного кода. Командный архив gbf_tmdb.zip, moods.py.
# Использованы веса жанров и формула автора, добавлена поддержка IMDb.


@dataclass(frozen=True)
class Mood:
    """Вес жанров и список ключевых слов для одного настроения.

    Attributes:
        genre_weights: Пары «ID жанра TMDB, вес жанра».
        keyword_ids: Идентификаторы ключевых слов TMDB.
    """

    genre_weights: tuple[tuple[int, float], ...]
    keyword_ids: tuple[int, ...] = ()

    @property
    def genres(self):
        """Вернуть названия жанров, которые понимает поиск IMDb."""
        weights = dict(self.genre_weights)
        return tuple(name for name, code in GENRE_IDS.items() if code in weights)

    def calculate_genre_score(self, movie_genre_ids):
        """Сложить веса жанров, присутствующих у фильма.

        Args:
            movie_genre_ids: Идентификаторы жанров фильма.

        Returns:
            Суммарный вес совпавших жанров.
        """
        score = 0.0
        for genre_id, weight in self.genre_weights:
            if genre_id in movie_genre_ids:
                score += weight
        return score

    def calculate_keyword_score(self, movie_keyword_ids):
        """Посчитать, какая доля ключевых слов настроения есть у фильма.

        Args:
            movie_keyword_ids: Идентификаторы ключевых слов фильма.

        Returns:
            Доля совпадений от 0 до 1. Без ключевых слов настроения — 0.
        """
        if not self.keyword_ids:
            return 0.0
        matches = sum(
            keyword in movie_keyword_ids for keyword in self.keyword_ids
        )
        return matches / len(self.keyword_ids)

    def calculate_score(self, movie_genre_ids, movie_keyword_ids=()):
        """Уточнить оценку по жанрам с помощью ключевых слов.

        Args:
            movie_genre_ids: Идентификаторы жанров фильма.
            movie_keyword_ids: Идентификаторы ключевых слов фильма.

        Returns:
            Оценка по формуле «жанровый вес × (1 + доля совпадений)».
        """
        genre_score = self.calculate_genre_score(movie_genre_ids)
        keyword_score = self.calculate_keyword_score(movie_keyword_ids)
        return genre_score * (keyword_score + 1)


MOODS = {
    "Повеселиться": Mood(
        ((35, 0.75), (16, 0.25)),
        (303310, 324713, 325765, 325782),
    ),
    "Уютный вечер": Mood(
        ((10749, 0.3), (10751, 0.3), (35, 0.2), (18, 0.2)),
        (9763, 6054, 18035, 10683),
    ),
    "Погрустить": Mood(((18, 0.65), (10749, 0.35))),
    "Пощекотать нервы": Mood(((53, 0.4), (27, 0.35), (9648, 0.25))),
    "Приключения и открытия": Mood(
        ((12, 0.2), (14, 0.35), (878, 0.35), (10751, 0.1)),
        (170362, 1566, 322942, 170351),
    ),
    "Экшен и адреналин": Mood(((28, 0.3), (12, 0.3), (53, 0.2), (80, 0.2))),
}

# Конец заимствованного кода из командного архива gbf_tmdb.zip.


def movie_genre_ids(genres):
    """Перевести известные жанры IMDb в числовые идентификаторы TMDB.

    Args:
        genres: Названия жанров в карточке IMDb.

    Returns:
        Множество идентификаторов TMDB для известных жанров.
    """
    return {GENRE_IDS[genre] for genre in genres if genre in GENRE_IDS}
