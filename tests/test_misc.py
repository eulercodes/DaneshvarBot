import pytest

from bot import schema as S
from bot import scoring, validation
from bot.config import ConfigError, load_config, parse_hhmm
from bot.text import norm_org, norm_person


def test_name_normalisation():
    assert norm_person("Dr. Ada  Lovelace") == norm_person("ada lovelace") == "ada lovelace"
    assert norm_person("Prof. Dr. Ing. Hans Müller") == "hans müller"
    assert norm_person("Dr") == "dr"  # a lone token is never stripped to nothing
    assert norm_org("The University of  Tehran") == norm_org("university of tehran")


@pytest.mark.parametrize(
    "raw,ok",
    [
        ("example.edu/x", True),
        ("http://a.b/c", True),
        ("javascript:alert(1)", False),
        ("a b", False),
        ("ftp://x.org/a", False),
        ("mailto:a@b.c", False),
        ("example.edu:8080/x", True),
        ("localhost", False),
    ],
)
def test_url_validation(raw, ok):
    if ok:
        assert validation.url(raw).startswith("http")
    else:
        with pytest.raises(ValueError):
            validation.url(raw)


def test_other_validators():
    assert validation.email(" A@B.EDU ") == "a@b.edu"
    with pytest.raises(ValueError):
        validation.email("nope")
    assert validation.integer("1,200") == 1200 and validation.integer("") is None
    with pytest.raises(ValueError):
        validation.integer("-3")
    assert validation.tri("y") == "Yes" and validation.eng_field("ce / ee") == "CE / EE"
    with pytest.raises(ValueError):
        validation.eng_field("Chem")


def test_scoring_matches_workbook_sample():
    data = {S.COL_FIT: "8.5", S.COL_PAPER_SCORE: "8", S.COL_H_INDEX: "14", S.COL_RESPONSE_STATUS: "Positive"}
    assert scoring.overall(data, "M", scoring.Weights()) == 7.75
    doctorate = {
        S.COL_FIT: "9",
        S.COL_PAPER_SCORE: "9",
        S.COL_H_INDEX: "21",
        S.COL_RESPONSE_STATUS: "Positive",
        S.COL_FUNDING: "Yes",
        S.COL_FULLY_FUNDED: "Yes",
    }
    assert scoring.overall(doctorate, "D", scoring.Weights()) == 8.9
    assert (
        scoring.priority(8.9) == "High"
        and scoring.priority(7.0) == "Medium"
        and scoring.priority(6.99) == "Low"
    )
    assert scoring.overall({}, "M", scoring.Weights()) is None


def test_missing_fit_and_paper_do_not_punish():
    # Same behaviour as the workbook: absent fit/paper are left out of the average, while
    # academic impact (0 without an h-index) and communication always count.
    assert scoring.overall({S.COL_RESPONSE_STATUS: "Positive"}, "M", scoring.Weights()) == 4.29
    with_fit = {S.COL_RESPONSE_STATUS: "Positive", S.COL_FIT: "9"}
    assert scoring.overall(with_fit, "M", scoring.Weights()) == 6.46


def test_weights_from_json_ignores_garbage():
    w = scoring.Weights.from_json({"fit": 1, "bogus": 5, "paper": -2, "comm": "x"})
    assert w.fit == 1 and w.paper == 0.20 and w.comm == 0.15


def test_config_requires_admin_and_database(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "1:x")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ConfigError, match="DATABASE_URL"):
        load_config()
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@h/d")
    monkeypatch.setenv("ADMIN_USER_IDS", "")
    with pytest.raises(ConfigError, match="ADMIN_USER_IDS"):
        load_config()
    monkeypatch.setenv("ADMIN_USER_IDS", "5, 6")
    cfg = load_config()
    assert cfg.admin_ids == frozenset({5, 6}) and cfg.is_public
    assert "u:p" not in repr(cfg)  # credentials never appear in reprs or logs
    monkeypatch.setenv("ALLOWED_USER_IDS", "abc")
    with pytest.raises(ConfigError):
        load_config()


def test_parse_hhmm():
    assert parse_hhmm("08:30").minute == 30
    with pytest.raises(ConfigError):
        parse_hhmm("nope")
