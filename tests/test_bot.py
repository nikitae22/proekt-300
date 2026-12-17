import json

import pytest

from bot import ANY, DEMO_DATA, FIND, PICK, DemoCatalog, MovieBot, main, poll
from catalog import ServiceError
from recommend import WatchProviders


@pytest.fixture
def bot():
    return MovieBot(DemoCatalog(DEMO_DATA), WatchProviders())


def test_complete_dialog_and_weighted_order(bot):
    assert PICK in bot.handle(1, "/start")[1]
    assert "Уютный вечер" in bot.handle(1, PICK)[1]
    assert "Семейный" in bot.handle(1, "Уютный вечер")[1]
    assert "PG" in bot.handle(1, "Семейный")[1]
    replies, choices = bot.handle(1, "PG")
    assert replies[0].startswith("Up (2009)")
    assert replies[1].startswith("WALL·E (2008)")
    assert PICK in choices


def test_optional_filters_wrong_input_and_independent_chats(bot):
    bot.handle(1, PICK)
    bot.handle(2, FIND)
    replies, options = bot.handle(1, "ошибка")
    assert replies == ["Выбери один из вариантов."]
    assert ANY in options
    assert "Inception" in bot.handle(2, "Inception")[0][0]
    bot.handle(1, ANY)
    bot.handle(1, ANY)
    replies, _ = bot.handle(1, ANY)
    assert len(replies) == 3


def test_cancel_invalid_title_and_no_results(bot):
    bot.handle(1, FIND)
    assert "от 1 до 120" in bot.handle(1, "")[0][0]
    assert PICK in bot.handle(1, "/cancel")[1]
    bot.handle(1, FIND)
    assert "не найдены" in bot.handle(1, "missing title")[0][0]


def test_main_handles_demo_and_missing_live_keys(capsys, monkeypatch):
    assert main(["--demo"]) == 0
    assert "WALL·E" in capsys.readouterr().out
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TMDB_READ_TOKEN", raising=False)
    assert main([]) == 2
    assert "TMDB_READ_TOKEN" in capsys.readouterr().err


def test_demo_uses_path_from_cli(tmp_path, capsys, monkeypatch):
    collection = [{
        "id": "tt123", "type": "movie", "title": "Фильм из моего файла",
        "genres": ["Family"], "certificate": "PG",
    }]
    path = tmp_path / "свои фильмы.json"
    data = json.dumps(collection, ensure_ascii=False)
    path.write_text(data, encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    assert main(["--demo", "--demo-data", path.name]) == 0
    output = capsys.readouterr().out
    assert "Фильм из моего файла" in output
    assert "WALL·E" not in output


def test_poll_ignores_groups_and_advances_offset(bot):
    messages = []

    def request(url, *, body, **kwargs):
        if url.endswith("/sendMessage"):
            messages.append(body)
            return {"ok": True}
        if body["offset"]:
            assert body["offset"] == 10
            raise KeyboardInterrupt
        return {"ok": True, "result": [
            {"update_id": 8, "message": {"chat": {"id": -1, "type": "group"},
                                         "text": "/start"}},
            {"update_id": 9, "message": {"chat": {"id": 1, "type": "private"},
                                         "text": "/start"}},
        ]}

    with pytest.raises(KeyboardInterrupt):
        poll("test", bot, request)
    assert [message["chat_id"] for message in messages] == [1]


def test_tmdb_dialog_filters_age_and_shows_russian_providers():
    from catalog import TmdbCatalog

    def request(url, *, headers, params=None):
        assert headers == {"Authorization": "Bearer test-token"}
        if url.endswith("/discover/movie"):
            assert params["with_genres"] == 10751
            assert params["certification.lte"] == "PG"
            return {"results": [{
                "id": 13, "title": "Семейный фильм", "genre_ids": [10751, 35],
            }]}
        if url.endswith("/release_dates"):
            return {"results": [{"iso_3166_1": "US", "release_dates": [
                {"certification": "PG"},
            ]}]}
        assert url.endswith("/movie/13/watch/providers")
        return {"results": {"RU": {"flatrate": [{"provider_name": "Okko"}]}}}

    catalog = TmdbCatalog("test-token", request)
    bot = MovieBot(catalog, WatchProviders("test-token", request))
    for answer in (PICK, "Уютный вечер", "Семейный"):
        bot.handle(1, answer)
    replies, _ = bot.handle(1, "PG")
    assert len(replies) == 1
    assert "TMDB · нет оценки · PG" in replies[0]
    assert "Россия, JustWatch через TMDB · Okko" in replies[0]
    assert "https://www.themoviedb.org/movie/13" in replies[0]


def test_poll_logs_send_failure_and_continues(bot, capsys, monkeypatch):
    delays = []
    monkeypatch.setattr("bot.time.sleep", delays.append)

    def request(url, *, body, **kwargs):
        if url.endswith("/sendMessage"):
            raise ServiceError(503)
        if body["offset"]:
            assert body["offset"] == 10
            raise KeyboardInterrupt
        message = {"chat": {"id": 1, "type": "private"}, "text": "/start"}
        return {"ok": True, "result": [{"update_id": 9, "message": message}]}

    with pytest.raises(KeyboardInterrupt):
        poll("test-token", bot, request)
    error_output = capsys.readouterr().err
    assert "Ошибка при отправке сообщений: HTTP 503" in error_output
    assert "test-token" not in error_output
    assert delays == [5]
