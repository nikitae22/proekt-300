import pytest
import requests

from catalog import (
    ServiceError, TmdbCatalog, parse_movie, parse_tmdb_movie, request_json,
)


def sample(**changes):
    return {"id": 14160, "title": " Вверх ", "original_title": "Up",
            "genre_ids": [16, 10751], "release_date": "2009-05-29",
            "vote_average": 8, "vote_count": 100, **changes}


def test_parse_movie_checks_demo_shape_and_normalizes_title():
    record = {
        "id": "tt1", "title": " Up ", "type": "movie", "genres": ["Family"],
    }
    assert parse_movie(record).title == "Up"
    assert parse_movie(dict(record, type="tv")) is None
    assert parse_movie(dict(record, genres="Family")) is None


def test_parse_tmdb_movie_converts_genres_title_and_year():
    movie = parse_tmdb_movie(sample())
    assert movie.movie_id == 14160
    assert movie.title == "Вверх"
    assert (movie.original_title, movie.year) == ("Up", 2009)
    assert movie.genres == ("Animation", "Family")
    assert parse_tmdb_movie(sample(id="bad")) is None
    assert parse_tmdb_movie(sample(release_date=None)).year is None


def test_search_uses_tmdb_title_endpoint_and_bearer_token():
    def request(url, *, params, headers):
        assert url.endswith("/search/movie")
        assert params["query"] == "Up"
        assert headers == {"Authorization": "Bearer test-token"}
        return {"results": [sample()]}

    catalog = TmdbCatalog("test-token", request)
    assert catalog.search(title="Up")[0].original_title == "Up"


def test_discover_passes_genre_and_us_certification():
    def request(url, *, params, headers):
        assert url.endswith("/discover/movie")
        assert params["with_genres"] == 10751
        assert params["region"] == params["certification_country"] == "US"
        assert params["certification.lte"] == "PG"
        return {"results": [sample()]}

    assert TmdbCatalog("test-token", request).search(
        genre="Family", certificate="PG",
    )[0].genres == ("Animation", "Family")


def test_certification_checks_us_and_caches_results():
    calls = []

    def request(url, **kwargs):
        calls.append(url)
        return {"results": [
            {"iso_3166_1": "GB", "release_dates": [{"certification": "PG"}]},
            {"iso_3166_1": "US", "release_dates": [
                {"certification": "PG"}, {"certification": "R"},
            ]},
        ]}

    catalog = TmdbCatalog("test-token", request)
    movie = parse_tmdb_movie(sample())
    assert catalog.certify(movie).certificate == "R"
    assert catalog.certify(movie).certificate == "R"
    assert len(calls) == 1 and calls[0].endswith("/movie/14160/release_dates")


def test_invalid_response_raises_service_error():
    def request(*args, **kwargs):
        return {"results": "invalid"}

    with pytest.raises(ServiceError):
        TmdbCatalog("test-token", request).search()


def test_timeout_or_network_error_is_reported(monkeypatch):
    def offline(*args, **kwargs):
        raise requests.ConnectionError("offline")

    monkeypatch.setattr("catalog.requests.request", offline)
    with pytest.raises(ServiceError):
        request_json("https://example.test")
