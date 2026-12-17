from catalog import Movie, ServiceError
from recommend import WatchProviders, fits, movie_card, rank_movies


def sample(movie_id=13, title="Up", genres=("Family", "Comedy"),
           certificate="PG", rating=8.3):
    return Movie(movie_id, title, genres, certificate, 2009, rating, 100)


def test_fits_applies_genre_and_age():
    assert fits(sample(), "Family", "PG")
    assert fits(sample(certificate=None), "Family")
    assert not fits(sample(certificate=None), "Family", "PG")
    assert not fits(sample(certificate="R"), "Family", "PG")
    assert not fits(sample(), "Horror", "PG")


def test_rank_applies_participant_weights_and_removes_duplicates():
    up = sample()
    other = sample("tt2", "Other", ("Family",), rating=9)
    wrong = sample("tt3", "Wrong", certificate="R")

    class Catalog:
        def search(self, *args):
            return [other, up, up, wrong]

    assert rank_movies(Catalog(), mood="Уютный вечер", genre="Family",
                       certificate="PG") == [up, other]


def test_title_match_prioritizes_exact_title():
    up = sample()
    sequel = sample("tt2", "Up Again", rating=9)

    class Catalog:
        def search(self, *args):
            return [sequel, up]

    assert rank_movies(Catalog(), title="up") == [up, sequel]


def test_lookup_uses_ru_offers_and_normalizes_provider_names():
    def request(url, **kwargs):
        assert url.endswith("/movie/13/watch/providers")
        return {"results": {
            "RU": {"flatrate": [{"provider_name": "Kinopoisk HD"}]},
            "US": {"buy": [{"provider_name": "Okko"}]},
        }}

    assert WatchProviders("test", request).lookup(sample()) == ["Кинопоиск"]
    assert WatchProviders().lookup(sample()) == []


def test_service_failure_preserves_cinema_links():
    def request(*args, **kwargs):
        raise ServiceError()

    card = movie_card(sample(), WatchProviders("test", request))
    assert "временно недоступна" in card
    for domain in ("kinopoisk.ru", "ivi.ru", "kion.ru", "okko.tv"):
        assert domain in card


def test_rank_checks_actual_certificate_before_recommending():
    from dataclasses import replace

    class Catalog:
        def search(self, *args):
            return [sample(13, certificate=None), sample(14, certificate=None),
                    sample(15, certificate=None)]

        def certify(self, movie):
            if movie.movie_id == 15:
                return movie
            certificate = "PG" if movie.movie_id == 14 else "R"
            return replace(movie, certificate=certificate)

    assert [movie.movie_id for movie in rank_movies(
        Catalog(), genre="Family", certificate="PG",
    )] == [14]
