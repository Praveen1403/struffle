import datetime as dt
import json
from unittest.mock import MagicMock

import pytest
from typer.testing import CliRunner

from struffle import agents, db, make, publish
from struffle.llm import AIError

NOW = dt.datetime.now(dt.timezone.utc)


def _ago(days):
    return publish._utc(NOW - dt.timedelta(days=days))


def _video(vid, views, days=10, claimed=False, licence="youtube"):
    return {"id": vid, "snippet": {"title": f"title {vid}", "channelTitle": "someone", "publishedAt": _ago(days)}, "statistics": {"viewCount": str(views)},
            "status": {"license": licence}, "contentDetails": {"licensedContent": claimed}}


@pytest.fixture
def yt(tmp_path, monkeypatch):
    (tmp_path / "a.json").write_text("{}", encoding="utf-8")
    fake = MagicMock()
    monkeypatch.setattr(agents, "ROOT", tmp_path)
    monkeypatch.setattr(db, "PATH", tmp_path / "t.db")
    monkeypatch.setattr(publish, "config", lambda name: {"token": "a.json"})
    monkeypatch.setattr(publish, "_service", lambda c: fake)
    monkeypatch.setattr(make, "load_env", lambda: None)
    db.init()

    def finds(*videos):
        fake.search.return_value.list.return_value.execute.return_value = {"items": [{"id": {"videoId": v["id"]}} for v in videos]}
        fake.videos.return_value.list.return_value.execute.return_value = {"items": list(videos)}
    fake.finds = finds
    return fake


def _answers(monkeypatch, *videos):
    fake = MagicMock(return_value={"videos": list(videos)})
    monkeypatch.setattr(agents, "ask", fake)
    return fake


def _rows():
    return {r["video_id"]: r for r in db.list_candidates("a")}


def test_scout_sorts_by_views_per_day_and_labels_rights(yt):
    yt.finds(_video("old", 1000, days=10), _video("new", 900, days=1), _video("cc", 10, licence="creativeCommon"), _video("both", 5, claimed=True, licence="creativeCommon"))
    assert agents.scout("a", "sleep") == ["new", "old", "cc", "both"]
    rows = _rows()
    assert {k: r["rights"] for k, r in rows.items()} == {"new": "standard", "old": "standard", "cc": "cc-by", "both": "claimed"}
    assert rows["old"]["views_per_day"] == 100


def test_scout_with_hidden_views_no_results_or_no_sign_in(yt, tmp_path):
    hidden = _video("h", 0)
    hidden["statistics"] = {}
    yt.finds(hidden)
    assert agents.scout("a", "sleep") == ["h"]
    yt.finds()
    assert agents.scout("a", "nothing") == []
    (tmp_path / "a.json").unlink()
    with pytest.raises(FileNotFoundError, match="struffle auth a"):
        agents.scout("a", "sleep")


def test_scout_drops_old_rows_and_a_refresh_keeps_the_verdict(yt):
    yt.finds(_video("stale", 10), _video("again", 10))
    agents.scout("a", "sleep")
    db.judge_candidate("again", "a", "remake", "good", "a topic")
    with db._tx() as c:
        c.execute("UPDATE candidates SET fetched_at = ? WHERE video_id = 'stale'", (_ago(31),))
    yt.finds(_video("again", 5000))
    agents.scout("a", "rest")
    assert list(_rows()) == ["again"]
    assert (_rows()["again"]["views"], _rows()["again"]["query"], _rows()["again"]["verdict"]) == (5000, "rest", "remake")


def test_analyse_judges_new_rows_once_and_drops_repeats(yt, monkeypatch, tmp_path):
    topics = tmp_path / "topics.txt"
    topics.write_text("# drinking warm water before breakfast every morning\n", encoding="utf-8")
    yt.finds(_video("v1", 40), _video("v2", 30), _video("v3", 20), _video("v4", 10))
    agents.scout("a", "sleep")
    ask = _answers(monkeypatch,
                   {"id": "v1", "verdict": "remake", "reason": "fits", "topic": "# Why quiet evenings\nmake tomorrow easier.", "rights": "cc-by"},
                   {"id": "v2", "verdict": "remake", "reason": "fits", "topic": "drinking warm water every morning before breakfast"},
                   {"id": "v3", "verdict": "skip", "reason": "off topic", "topic": "ignored"},
                   {"id": "v4", "verdict": "remake", "reason": "fits", "topic": ""})
    assert agents.analyse("a", topics) == 4
    rows = _rows()
    assert (rows["v1"]["verdict"], rows["v1"]["topic"], rows["v1"]["rights"]) == ("remake", "Why quiet evenings make tomorrow easier", "standard")
    assert [rows[v]["verdict"] for v in ("v2", "v3", "v4")] == ["skip"] * 3 and not any(rows[v]["topic"] for v in ("v2", "v3", "v4"))
    assert agents.analyse("a", topics) == 0 and ask.call_count == 1


def test_analyse_survives_a_bad_ai_reply(yt, monkeypatch, tmp_path):
    yt.finds(_video("v1", 20), _video("v2", 10))
    agents.scout("a", "sleep")
    _answers(monkeypatch, "junk", {"id": "made-up", "verdict": "skip", "reason": "x", "topic": ""}, {"id": "v1", "verdict": "post it", "reason": "x", "topic": ""},
             {"id": ["v1"], "verdict": "skip"}, {"id": "v2", "verdict": "skip", "reason": "no", "topic": ""})
    assert agents.analyse("a", tmp_path / "none.txt") == 1
    assert _rows()["v1"]["verdict"] is None  # asked again next time
    monkeypatch.setattr(agents, "ask", lambda *a, **k: {"videos": None})
    with pytest.raises(AIError, match="no usable verdicts"):
        agents.analyse("a", tmp_path / "none.txt")


def test_command_shows_the_videos_even_when_the_ai_fails(yt, monkeypatch):
    yt.finds(_video("v1", 20))
    monkeypatch.setattr(agents, "ask", MagicMock(side_effect=AIError("no key")))
    out = CliRunner().invoke(make.app, ["scout", "sleep", "--channel", "a"])
    assert out.exit_code == 1 and "watch?v=v1" in out.output and "not judged" in out.output and "no key" in out.output


@pytest.fixture
def channel(yt, tmp_path, monkeypatch):
    """A channel with 6 Shorts and 6 long videos; s0 and l0 have the most views."""
    (tmp_path / "a.json").write_text(json.dumps({"scopes": publish.SCOPES}), encoding="utf-8")
    rows = [[f"{k[0]}{i}", k, 1000 - i, 50.5, 2, 1] for k in ("shorts", "long") for i in range(6)]
    yt.rows, yt.private, yt.ages, yt.uploads = rows, set(), {}, []
    yt.channels.return_value.list.return_value.execute.return_value = {"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU"}}}]}
    yt.playlistItems.return_value.list.return_value.execute.side_effect = lambda: {"items": [{"contentDetails": {"videoId": v}} for v in yt.uploads]}

    def query(dimensions, filters="", **_):
        assert dimensions == "video" and filters in ("", "creatorContentType==shorts")  # all the real API accepts
        return MagicMock(execute=lambda: {"rows": [[v, *numbers] for v, kind, *numbers in yt.rows if not filters or kind == "shorts"]})
    yt.reports.return_value.query.side_effect = query
    yt.videos.return_value.list.side_effect = lambda part, id: MagicMock(execute=lambda: {"items": [
        {"id": v, "snippet": {"title": f"title {v}", "publishedAt": _ago(yt.ages.get(v, 200))}, "statistics": {"viewCount": "500"}, "contentDetails": {"duration": "PT5M1S" if v[0] == "l" else "PT35S"}, "status": {"privacyStatus": "private" if v in yt.private else "public"}} for v in id.split(",")]})
    monkeypatch.setattr(publish, "_service", lambda c, *api: yt)
    return yt


def test_performance_splits_kinds_and_never_lists_a_video_twice(channel):
    channel.rows.append(["s9", "shorts", 9000, 80, 5, 3])
    channel.private = {"l5"}
    perf = agents.performance("a")
    ids = {(k, side): [r["id"] for r in rows] for k in ("shorts", "long") for side, rows in perf[k].items()}
    assert ids == {("shorts", "best"): ["s9", "s0", "s1"], ("shorts", "worst"): ["s3", "s4", "s5"], ("long", "best"): ["l0", "l1"], ("long", "worst"): ["l3", "l4"]}
    assert perf["shorts"]["best"][0]["views_per_day"] == 100  # 9000 views over the 90 days, not over the video's whole life
    assert (dt.date.fromisoformat(perf["end"]) - dt.date.fromisoformat(perf["start"])).days == 92


def test_performance_counts_new_videos_with_live_views(channel):
    channel.rows = channel.rows[:7]  # s0-s5 and l0
    channel.uploads, channel.ages = ["s0", "sNew", "lNew", "lOld", "s8"], {"s0": 10, "sNew": 1, "lNew": 2, "s8": 0.1}
    perf = agents.performance("a")  # 7 in Analytics + 3 new ones; lOld has no views in the 90 days
    rows = {r["id"]: r for k in ("shorts", "long") for side in perf[k].values() for r in side}
    assert {r["id"] for r in perf["long"]["best"]} == {"lNew"} and "lOld" not in rows
    assert (rows["sNew"]["views"], rows["sNew"]["views_per_day"], rows["sNew"]["averageViewPercentage"]) == (500, 500, None)
    assert rows["s8"]["views_per_day"] == 500  # a few hours old counts as one day
    assert (rows["s0"]["views"], rows["s0"]["views_per_day"], rows["s0"]["averageViewPercentage"]) == (500, 50, 50.5)


def test_performance_stops_without_access_or_with_too_few_videos(channel, tmp_path):
    channel.private = {"s0", "s1", "s2"}
    with pytest.raises(ValueError, match="has 9 public"):
        agents.performance("a")
    channel.rows = []
    with pytest.raises(ValueError, match="has 0 public"):
        agents.performance("a")
    (tmp_path / "a.json").write_text(json.dumps({"scopes": publish.SCOPES[:2]}), encoding="utf-8")
    with pytest.raises(ValueError, match="struffle auth a"):
        agents.performance("a")


def test_strategy_sends_the_numbers_and_saves_new_topics(channel, monkeypatch, tmp_path):
    ask = MagicMock(return_value={"pattern": "calm wins", "topics": ["quiet evenings make tomorrow easier", "already have this exact topic"]})
    monkeypatch.setattr("struffle.llm.ask", ask)
    topics = tmp_path / "topics.txt"
    topics.write_text("already have this exact topic\n", encoding="utf-8")
    assert agents.strategy(agents.performance("a"), 5, topics) == ("calm wins", ["quiet evenings make tomorrow easier"])
    assert make.read_topics(topics) == ["already have this exact topic", "quiet evenings make tomorrow easier"]
    prompt, schema = ask.call_args.args[0][0]["content"], ask.call_args.args[2]
    assert "title s0" in prompt and '"views": 1000' in prompt and schema["required"] == ["pattern", "topics"]
    make.write_ideas(5, "", topics)
    assert ask.call_args.args[2]["required"] == ["topics"] and "pattern" not in ask.call_args.args[0][0]["content"]


def test_strategy_command_fails_in_one_line(channel):
    channel.rows = []
    out = CliRunner().invoke(make.app, ["strategy", "--channel", "a"])
    assert out.exit_code == 1 and "FAILED: too little data" in out.output
