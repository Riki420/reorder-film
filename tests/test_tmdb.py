"""Client TMDb senza internet: cache, alias dopo la rinomina, saga/regia/sport, offline."""

import time

import pytest
import requests
from conftest import match

from reorder_film.tmdb import MovieMatch, OfflineError, TMDbClient, _norm, best_trailer


def _client_with(entries: dict) -> TMDbClient:
    c = TMDbClient("chiave-finta")
    c._cache = {f"{_norm(t)}|{y or ''}": {"t": time.time(), "v": m.to_dict() if m else None}
                for (t, y), m in entries.items()}
    return c


def test_vecchi_dati_senza_campi_nuovi_si_leggono():
    data = match(680, "Pulp Fiction", 1994, ["Thriller"]).to_dict()
    data.pop("directors")
    data["campo_sconosciuto"] = 1
    m = MovieMatch.from_dict(data)
    assert m.title == "Pulp Fiction" and m.directors is None


def test_cache_e_alias_dopo_la_rinomina():
    pulp = match(680, "Pulp Fiction", 1994, ["Thriller"])
    c = _client_with({("pulp fiction m1080p", 1994): pulp})
    assert c.cached_match("Pulp Fiction", 1994) == (False, None)
    c.remember_alias(("pulp fiction m1080p", 1994), ("Pulp Fiction", 1994))
    found, m = c.cached_match("Pulp Fiction", 1994)
    assert found and m.tmdb_id == 680
    # la data resta quella originale: la scadenza dei 6 mesi non si allunga
    assert c._cache["pulp fiction|1994"]["t"] == c._cache["pulp fiction m1080p|1994"]["t"]


def test_saga_regia_sport_e_simili_in_una_chiamata(monkeypatch):
    c = TMDbClient("chiave-finta")
    calls = []

    def fake_get(path, _attempts=5, **params):
        calls.append((path, params.get("append_to_response"), params.get("include_video_language")))
        return {
            "belongs_to_collection": {"id": 1575, "name": "Rocky - Collezione"},
            "credits": {"crew": [{"job": "Director", "name": "John G. Avildsen"},
                                 {"job": "Writer", "name": "Sylvester Stallone"}]},
            "keywords": {"keywords": [{"name": "boxing"}, {"name": "underdog"}]},
            "recommendations": {"results": [{"id": 1367, "title": "Rocky II", "release_date": "1979-06-15"}]},
            "videos": {"results": [{"site": "YouTube", "key": "abc", "type": "Trailer", "iso_639_1": "en"}]},
        }

    monkeypatch.setattr(c, "_get", fake_get)
    rocky = MovieMatch(1366, "Rocky", "Rocky", 1976, "Dramma", ["Dramma"], None, "", 7.8)
    assert c.fill_collection(rocky)
    assert calls == [("/movie/1366", "credits,keywords,recommendations,videos,images", "it,en,null")]
    assert rocky.collection == "Rocky - Collezione"
    assert rocky.directors == ["John G. Avildsen"]
    assert rocky.sport and rocky.genres == ["Sportivo", "Dramma"]
    assert rocky.similar == [{"id": 1367, "title": "Rocky II", "year": 1979}]
    assert (rocky.trailer, rocky.trailer_lang) == ("abc", "en")
    # la seconda volta viene dalla cache, anche offline
    again = MovieMatch(1366, "Rocky", "Rocky", 1976, "Dramma", ["Dramma"], None, "", 7.8)
    assert c.fill_collection(again, offline=True) and len(calls) == 1


def _video(key, lang, kind="Trailer", site="YouTube", official=True):
    return {"key": key, "iso_639_1": lang, "type": kind, "site": site, "official": official}


@pytest.mark.parametrize("videos, expected", [
    ([_video("en1", "en"), _video("it1", "it")], ("it1", "it")),            # prima l'italiano
    ([_video("tz", "it", "Teaser"), _video("tr", "it")], ("tr", "it")),      # trailer prima del teaser
    ([_video("c", "it", "Clip"), _video("f", "en", "Featurette")], ("", None)),  # niente spezzoni
    ([_video("v", "it", site="Vimeo")], ("", None)),                          # solo YouTube
    ([_video("u", "en", official=False), _video("o", "en")], ("o", "en")),  # gli ufficiali prima
    ([], ("", None)),
])
def test_scelta_del_trailer(videos, expected):
    assert best_trailer(videos) == expected


def test_offline_si_riconosce(monkeypatch):
    def no_network(*_a, **_k):
        raise requests.ConnectionError("niente rete")

    monkeypatch.setattr(requests.Session, "get", no_network)
    c = TMDbClient("chiave-finta")
    with pytest.raises(OfflineError):
        c.genres(attempts=1)
