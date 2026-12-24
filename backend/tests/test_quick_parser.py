import uuid
from datetime import date, time

import pytest

from app.services.quick_parser import AreaRef, ProjectRef, QuickAddParser


@pytest.fixture
def sample_refs():
    home_id = uuid.uuid4()
    lavoro_id = uuid.uuid4()
    studio_id = uuid.uuid4()

    regali_id = uuid.uuid4()
    compleanno_id = uuid.uuid4()
    backend_proj_id = uuid.uuid4()
    casa_nuova_id = uuid.uuid4()

    areas = [
        AreaRef(id=home_id, name="Home", slug="home"),
        AreaRef(id=lavoro_id, name="Lavoro", slug="lavoro"),
        AreaRef(id=studio_id, name="Studio", slug="studio"),
    ]
    projects = [
        ProjectRef(id=regali_id, name="Regali", area_id=home_id, parent_id=None),
        ProjectRef(id=compleanno_id, name="Compleanno", area_id=home_id, parent_id=regali_id),
        ProjectRef(id=backend_proj_id, name="Backend API", area_id=lavoro_id, parent_id=None),
        ProjectRef(id=casa_nuova_id, name="Casa Nuova", area_id=home_id, parent_id=None),
    ]
    return {
        "areas": areas,
        "projects": projects,
        "home_id": home_id,
        "lavoro_id": lavoro_id,
        "studio_id": studio_id,
        "regali_id": regali_id,
        "compleanno_id": compleanno_id,
        "backend_proj_id": backend_proj_id,
        "casa_nuova_id": casa_nuova_id,
    }


def test_plain_task_goes_to_inbox(sample_refs):
    parser = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=date(2026, 12, 2),
    )
    res = parser.parse("Chiamare idraulico")
    assert res.title == "Chiamare idraulico"
    assert res.status == "inbox"
    assert res.priority == 4
    assert res.due_date is None
    assert res.due_time is None
    assert res.estimated_minutes is None
    assert res.area_id is None
    assert res.project_id is None
    assert res.warnings == []


def test_full_todoist_like_expression(sample_refs):
    parser = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=date(2026, 12, 2),  # Wednesday
    )
    res = parser.parse("Comprare regalo marco #Home/Regali !!1 domani alle 18:30 ~30m")
    assert res.title == "Comprare regalo marco"
    assert res.area_id == sample_refs["home_id"]
    assert res.area_name == "Home"
    assert res.project_id == sample_refs["regali_id"]
    assert res.project_name == "Regali"
    assert res.priority == 1
    assert res.due_date == date(2026, 12, 3)
    assert res.due_time == time(18, 30)
    assert res.estimated_minutes == 30
    assert res.status == "active"
    assert res.warnings == []


def test_area_only_and_case_insensitive(sample_refs):
    parser = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=date(2026, 12, 2),
    )
    res = parser.parse("Pulire cucina #home")
    assert res.title == "Pulire cucina"
    assert res.area_id == sample_refs["home_id"]
    assert res.project_id is None
    assert res.status == "active"


def test_project_only_sets_area_automatically(sample_refs):
    parser = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=date(2026, 12, 2),
    )
    res = parser.parse("Comprare carta regalo #regali")
    assert res.project_id == sample_refs["regali_id"]
    assert res.area_id == sample_refs["home_id"]
    assert res.status == "active"


def test_subproject_path(sample_refs):
    parser = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=date(2026, 12, 2),
    )
    res = parser.parse("Ordinare torta #Regali/Compleanno")
    assert res.project_id == sample_refs["compleanno_id"]
    assert res.project_name == "Compleanno"
    assert res.area_id == sample_refs["home_id"]
    assert res.status == "active"


def test_multiword_project_quoted_and_hyphen_underscore(sample_refs):
    parser = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=date(2026, 12, 2),
    )
    res1 = parser.parse('Deploy v1 #Lavoro/"Backend API"')
    assert res1.project_id == sample_refs["backend_proj_id"]
    assert res1.area_id == sample_refs["lavoro_id"]
    assert res1.title == "Deploy v1"

    res2 = parser.parse("Scegliere divano #Casa-Nuova")
    assert res2.project_id == sample_refs["casa_nuova_id"]
    assert res2.title == "Scegliere divano"

    res3 = parser.parse("Dipingere parete #casa_nuova")
    assert res3.project_id == sample_refs["casa_nuova_id"]
    assert res3.title == "Dipingere parete"


def test_unknown_hash_token_keeps_inbox_and_warns(sample_refs):
    parser = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=date(2026, 12, 2),
    )
    res = parser.parse("Fare qualcosa #xyz")
    assert res.title == "Fare qualcosa"
    assert res.area_id is None
    assert res.project_id is None
    assert res.status == "inbox"
    assert len(res.warnings) == 1
    assert "#xyz" in res.warnings[0]


@pytest.mark.parametrize(
    ("token", "expected"),
    [
        ("!!1", 1),
        ("!!2", 2),
        ("!!3", 3),
        ("!!4", 4),
        ("!!", 1),
        ("p1", 1),
        ("p2", 2),
        ("p3", 3),
        ("p4", 4),
        ("P1", 1),
    ],
)
def test_priorities(sample_refs, token, expected):
    parser = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=date(2026, 12, 2),
    )
    res = parser.parse(f"Task test {token}")
    assert res.priority == expected
    assert res.title == "Task test"


def test_priority_not_matched_inside_words(sample_refs):
    parser = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=date(2026, 12, 2),
    )
    res = parser.parse("Aggiornare app1 e http2")
    assert res.priority == 4
    assert res.title == "Aggiornare app1 e http2"


def test_italian_dates(sample_refs):
    # 2026-12-02 is Wednesday (mercoledì)
    ref = date(2026, 12, 2)
    parser = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=ref,
    )

    assert parser.parse("Task oggi").due_date == date(2026, 12, 2)
    assert parser.parse("Task domani").due_date == date(2026, 12, 3)
    assert parser.parse("Task dopodomani").due_date == date(2026, 12, 4)
    assert parser.parse("Task tra 5 giorni").due_date == date(2026, 12, 7)
    assert parser.parse("Task tra 1 giorno").due_date == date(2026, 12, 3)

    # Weekdays: next occurrence strictly after today
    assert parser.parse("Task giovedì").due_date == date(2026, 12, 3)
    assert parser.parse("Task lunedi").due_date == date(2026, 12, 7)
    assert parser.parse("Task mercoledì").due_date == date(2026, 12, 9)

    # Explicit formats
    assert parser.parse("Task 15 dic").due_date == date(2026, 12, 15)
    assert parser.parse("Task 3 gennaio").due_date == date(2027, 1, 3)
    assert parser.parse("Task 15/12").due_date == date(2026, 12, 15)
    assert parser.parse("Task 2026-12-25").due_date == date(2026, 12, 25)


def test_time_formats(sample_refs):
    parser = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=date(2026, 12, 2),
    )
    res1 = parser.parse("Call alle 18")
    assert res1.due_time == time(18, 0)
    assert res1.title == "Call"

    res2 = parser.parse("Call alle 9:15")
    assert res2.due_time == time(9, 15)
    assert res2.title == "Call"

    res3 = parser.parse("Call domani 14:45")
    assert res3.due_time == time(14, 45)
    assert res3.due_date == date(2026, 12, 3)
    assert res3.title == "Call"


@pytest.mark.parametrize(
    ("token", "minutes"),
    [
        ("~15m", 15),
        ("~30m", 30),
        ("~1h", 60),
        ("~1.5h", 90),
        ("~2h30m", 150),
    ],
)
def test_durations(sample_refs, token, minutes):
    parser = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=date(2026, 12, 2),
    )
    res = parser.parse(f"Leggere articolo {token}")
    assert res.estimated_minutes == minutes
    assert res.title == "Leggere articolo"


@pytest.mark.parametrize("token", ["~0m", "~0h", "~0.0h"])
def test_zero_duration_ignored(sample_refs, token):
    parser = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=date(2026, 12, 2),
    )
    res = parser.parse(f"Leggere articolo {token}")
    assert res.estimated_minutes is None


def test_gtd_status_overrides(sample_refs):
    parser = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=date(2026, 12, 2),
    )
    res1 = parser.parse("Risposta commercialista @attesa #Lavoro")
    assert res1.status == "waiting_for"
    assert res1.area_id == sample_refs["lavoro_id"]
    assert res1.title == "Risposta commercialista"

    res2 = parser.parse("Imparare Rust @forse #Studio")
    assert res2.status == "someday_maybe"
    assert res2.area_id == sample_refs["studio_id"]
    assert res2.title == "Imparare Rust"

    res3 = parser.parse("Aspettare pacco @waiting")
    assert res3.status == "waiting_for"

    res4 = parser.parse("Viaggio in Giappone @someday")
    assert res4.status == "someday_maybe"


def test_empty_title_rejected(sample_refs):
    parser = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=date(2026, 12, 2),
    )
    with pytest.raises(ValueError, match="title"):
        parser.parse("#Home !!1 domani ~30m")


# --- Recurrence tests ---


@pytest.mark.parametrize(
    ("phrase", "expected_freq", "expected_interval", "expected_due"),
    [
        ("ogni giorno", "daily", 1, date(2026, 12, 3)),
        ("tutti i giorni", "daily", 1, date(2026, 12, 3)),
        ("ogni 3 giorni", "daily", 3, date(2026, 12, 3)),
        ("ogni 1 giorno", "daily", 1, date(2026, 12, 3)),
        ("ogni giorno feriale", "weekdays", 1, date(2026, 12, 3)),
        ("tutti i giorni feriali", "weekdays", 1, date(2026, 12, 3)),
        ("nei giorni feriali", "weekdays", 1, date(2026, 12, 3)),
        ("ogni feriale", "weekdays", 1, date(2026, 12, 3)),
        ("ogni weekend", "weekends", 1, date(2026, 12, 5)),
        ("ogni fine settimana", "weekends", 1, date(2026, 12, 5)),
        ("tutti i weekend", "weekends", 1, date(2026, 12, 5)),
        ("ogni settimana", "weekly", 1, date(2026, 12, 3)),
        ("ogni 2 settimane", "weekly", 2, date(2026, 12, 3)),
        ("ogni mese", "monthly", 1, date(2026, 12, 3)),
        ("ogni 3 mesi", "monthly", 3, date(2026, 12, 3)),
        ("ogni anno", "yearly", 1, date(2026, 12, 3)),
        ("ogni 2 anni", "yearly", 2, date(2026, 12, 3)),
    ],
)
def test_recurrence_base_frequencies(
    sample_refs, phrase, expected_freq, expected_interval, expected_due
):
    # 2026-12-03 is Thursday
    ref = date(2026, 12, 3)
    parser = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=ref,
    )
    res = parser.parse(f"Controllare email {phrase}")
    assert res.title == "Controllare email"
    assert res.recurrence_rule is not None
    assert res.recurrence_rule.frequency == expected_freq
    assert res.recurrence_rule.interval == expected_interval
    assert res.recurrence_rule.label is not None
    assert res.due_date == expected_due
    assert res.status == "active"


def test_recurrence_specific_weekdays_and_lists(sample_refs):
    # 2026-12-03 is Thursday (weekday=3)
    ref = date(2026, 12, 3)
    parser = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=ref,
    )

    res1 = parser.parse("Fare backup ogni venerdì alle 18")
    assert res1.title == "Fare backup"
    assert res1.due_date == date(2026, 12, 4)
    assert res1.due_time == time(18, 0)
    assert res1.recurrence_rule is not None
    assert res1.recurrence_rule.frequency == "weekly"
    assert res1.recurrence_rule.weekdays == [4]
    assert res1.recurrence_rule.label == "Ogni venerdì"
    assert res1.status == "active"

    res2 = parser.parse("Palestra ogni lunedì e giovedì")
    assert res2.title == "Palestra"
    assert res2.due_date == date(2026, 12, 3)  # Thursday itself!
    assert res2.recurrence_rule is not None
    assert res2.recurrence_rule.frequency == "weekly"
    assert res2.recurrence_rule.weekdays == [0, 3]
    assert res2.recurrence_rule.label == "Ogni lunedì e giovedì"

    res3 = parser.parse("Corsa ogni lun, mer e ven")
    assert res3.title == "Corsa"
    assert res3.due_date == date(2026, 12, 4)  # Friday
    assert res3.recurrence_rule is not None
    assert res3.recurrence_rule.frequency == "weekly"
    assert res3.recurrence_rule.weekdays == [0, 2, 4]

    res4 = parser.parse("Riunione ogni martedi e sab")
    assert res4.title == "Riunione"
    assert res4.recurrence_rule is not None
    assert res4.recurrence_rule.weekdays == [1, 5]


def test_recurrence_day_of_month_and_year_date(sample_refs):
    # 2026-12-03 is Thursday
    ref = date(2026, 12, 3)
    parser = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=ref,
    )

    res1 = parser.parse("Pagare affitto ogni 15 del mese")
    assert res1.title == "Pagare affitto"
    assert res1.due_date == date(2026, 12, 15)
    assert res1.recurrence_rule is not None
    assert res1.recurrence_rule.frequency == "monthly"
    assert res1.recurrence_rule.day_of_month == 15
    assert res1.recurrence_rule.label == "Ogni 15 del mese"

    res2 = parser.parse("Rinnovo dominio ogni 15 marzo")
    assert res2.title == "Rinnovo dominio"
    assert res2.due_date == date(2027, 3, 15)
    assert res2.recurrence_rule is not None
    assert res2.recurrence_rule.frequency == "yearly"
    assert res2.recurrence_rule.day_of_month == 15
    assert res2.recurrence_rule.month_of_year == 3
    assert res2.recurrence_rule.label == "Ogni 15 marzo"


@pytest.mark.parametrize(
    ("phrase", "expected_ordinal", "expected_wd", "expected_due"),
    [
        ("ogni primo lunedì del mese", 1, 0, date(2026, 12, 7)),
        ("ogni 1° lunedì del mese", 1, 0, date(2026, 12, 7)),
        ("ogni 1 lunedi del mese", 1, 0, date(2026, 12, 7)),
        ("ogni secondo giovedì del mese", 2, 3, date(2026, 12, 10)),
        ("ogni 2° venerdì del mese", 2, 4, date(2026, 12, 11)),
        ("ogni terzo mercoledì del mese", 3, 2, date(2026, 12, 16)),
        ("ogni 4° sabato del mese", 4, 5, date(2026, 12, 26)),
        ("ogni ultimo venerdì del mese", -1, 4, date(2026, 12, 25)),
        ("ogni ultimo giorno del mese", -1, None, date(2026, 12, 31)),
    ],
)
def test_recurrence_ordinal_monthly(
    sample_refs, phrase, expected_ordinal, expected_wd, expected_due
):
    ref = date(2026, 12, 3)
    parser = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=ref,
    )
    res = parser.parse(f"Report {phrase}")
    assert res.title == "Report"
    assert res.due_date == expected_due
    assert res.recurrence_rule is not None
    assert res.recurrence_rule.frequency == "monthly"
    assert res.recurrence_rule.ordinal == expected_ordinal
    assert res.recurrence_rule.ordinal_weekday == expected_wd


def test_recurrence_end_limits(sample_refs):
    ref = date(2026, 12, 3)
    parser = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=ref,
    )

    res1 = parser.parse("Prendere vitamine ogni giorno fino al 20/12")
    assert res1.title == "Prendere vitamine"
    assert res1.due_date == date(2026, 12, 3)
    assert res1.recurrence_rule is not None
    assert res1.recurrence_rule.end_date == date(2026, 12, 20)

    res2 = parser.parse("Corso inglese ogni lunedì fino al 30/06/2027")
    assert res2.title == "Corso inglese"
    assert res2.recurrence_rule is not None
    assert res2.recurrence_rule.end_date == date(2027, 6, 30)

    res3 = parser.parse("Fisioterapia ogni settimana per 8 volte")
    assert res3.title == "Fisioterapia"
    assert res3.recurrence_rule is not None
    assert res3.recurrence_rule.max_occurrences == 8

    res4 = parser.parse("Controllo ogni mese max 6 volte fino al 2027-06-30")
    assert res4.title == "Controllo"
    assert res4.recurrence_rule is not None
    assert res4.recurrence_rule.max_occurrences == 6
    assert res4.recurrence_rule.end_date == date(2027, 6, 30)

    res5 = parser.parse("Terapia ogni giorno fino al 15 gennaio")
    assert res5.title == "Terapia"
    assert res5.recurrence_rule is not None
    assert res5.recurrence_rule.end_date == date(2027, 1, 15)


def test_recurrence_combined_with_other_tokens(sample_refs):
    ref = date(2026, 12, 3)
    parser = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=ref,
    )

    res = parser.parse(
        "Review PR #Lavoro/Backend-API !!2 ~45m ogni lunedì e giovedì alle 10:30 per 10 volte"
    )
    assert res.title == "Review PR"
    assert res.area_id == sample_refs["lavoro_id"]
    assert res.project_id == sample_refs["backend_proj_id"]
    assert res.priority == 2
    assert res.estimated_minutes == 45
    assert res.due_date == date(2026, 12, 3)
    assert res.due_time == time(10, 30)
    assert res.status == "active"
    assert res.recurrence_rule is not None
    assert res.recurrence_rule.frequency == "weekly"
    assert res.recurrence_rule.weekdays == [0, 3]
    assert res.recurrence_rule.max_occurrences == 10

    # Explicit single due_date overrides compute_first_occurrence
    res_explicit_date = parser.parse("Pulizia #Home ogni settimana 10/12")
    assert res_explicit_date.title == "Pulizia"
    assert res_explicit_date.due_date == date(2026, 12, 10)
    assert res_explicit_date.recurrence_rule is not None
    assert res_explicit_date.recurrence_rule.weekdays == [3]  # 2026-12-10 is Thursday

    # @attesa overrides active status even with recurrence_rule
    res_waiting = parser.parse("Sollecito cliente @attesa ogni venerdì")
    assert res_waiting.status == "waiting_for"
    assert res_waiting.recurrence_rule is not None


def test_end_limit_ignored_without_recurrence(sample_refs):
    ref = date(2026, 12, 3)
    parser = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=ref,
    )
    res = parser.parse("Leggere capitolo per 2 volte")
    assert res.title == "Leggere capitolo per 2 volte"
    assert res.recurrence_rule is None



def test_recurrence_daily(sample_refs):
    ref = date(2026, 12, 2)  # Wednesday
    parser = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=ref,
    )

    for expr in ["ogni giorno", "tutti i giorni"]:
        res = parser.parse(f"Bere acqua {expr}")
        assert res.title == "Bere acqua"
        assert res.recurrence_rule is not None
        assert res.recurrence_rule.frequency == "daily"
        assert res.recurrence_rule.interval == 1
        assert res.recurrence_rule.label == "Ogni giorno"
        assert res.due_date == ref
        assert res.status == "active"

    res_n = parser.parse("Controllare piante ogni 3 giorni")
    assert res_n.title == "Controllare piante"
    assert res_n.recurrence_rule is not None
    assert res_n.recurrence_rule.frequency == "daily"
    assert res_n.recurrence_rule.interval == 3
    assert res_n.recurrence_rule.label == "Ogni 3 giorni"
    assert res_n.due_date == ref


def test_recurrence_weekdays_and_weekends(sample_refs):
    # 2026-12-05 is Saturday
    sat_ref = date(2026, 12, 5)
    parser_sat = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=sat_ref,
    )

    for expr in [
        "ogni giorno feriale",
        "tutti i giorni feriali",
        "nei giorni feriali",
        "tutti giorni feriali",
    ]:
        res = parser_sat.parse(f"Standup team {expr}")
        assert res.title == "Standup team"
        assert res.recurrence_rule is not None
        assert res.recurrence_rule.frequency == "weekdays"
        assert res.due_date == date(2026, 12, 7)  # Monday
        assert res.status == "active"

    # 2026-12-02 is Wednesday
    wed_ref = date(2026, 12, 2)
    parser_wed = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=wed_ref,
    )
    for expr in ["ogni weekend", "ogni fine settimana"]:
        res = parser_wed.parse(f"Pulizie casa {expr}")
        assert res.title == "Pulizie casa"
        assert res.recurrence_rule is not None
        assert res.recurrence_rule.frequency == "weekends"
        assert res.due_date == date(2026, 12, 5)  # Saturday
        assert res.status == "active"


def test_recurrence_weekly_and_weekdays_list(sample_refs):
    ref = date(2026, 12, 2)  # Wednesday (weekday 2)
    parser = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=ref,
    )

    res_week = parser.parse("Revisione settimanale ogni settimana")
    assert res_week.title == "Revisione settimanale"
    assert res_week.recurrence_rule is not None
    assert res_week.recurrence_rule.frequency == "weekly"
    assert res_week.recurrence_rule.interval == 1
    assert res_week.recurrence_rule.weekdays == [2]
    assert res_week.due_date == ref

    res_2w = parser.parse("Tagliare prato ogni 2 settimane")
    assert res_2w.title == "Tagliare prato"
    assert res_2w.recurrence_rule is not None
    assert res_2w.recurrence_rule.frequency == "weekly"
    assert res_2w.recurrence_rule.interval == 2
    assert res_2w.recurrence_rule.weekdays == [2]

    # Single weekday (with/without accent, short form)
    res_mon = parser.parse("Palestra ogni lunedì")
    assert res_mon.title == "Palestra"
    assert res_mon.recurrence_rule is not None
    assert res_mon.recurrence_rule.frequency == "weekly"
    assert res_mon.recurrence_rule.weekdays == [0]
    assert res_mon.due_date == date(2026, 12, 7)

    res_thu = parser.parse("Corsa ogni giovedi")
    assert res_thu.recurrence_rule is not None
    assert res_thu.recurrence_rule.weekdays == [3]
    assert res_thu.due_date == date(2026, 12, 3)

    res_sun = parser.parse("Chiamare nonna ogni dom")
    assert res_sun.title == "Chiamare nonna"
    assert res_sun.recurrence_rule is not None
    assert res_sun.recurrence_rule.weekdays == [6]
    assert res_sun.due_date == date(2026, 12, 6)

    # Multiple weekdays
    res_multi1 = parser.parse("Palestra ogni lunedì e giovedì")
    assert res_multi1.title == "Palestra"
    assert res_multi1.recurrence_rule is not None
    assert res_multi1.recurrence_rule.weekdays == [0, 3]
    assert res_multi1.due_date == date(2026, 12, 3)

    res_multi2 = parser.parse("Allenamento ogni lun, mer e ven")
    assert res_multi2.title == "Allenamento"
    assert res_multi2.recurrence_rule is not None
    assert res_multi2.recurrence_rule.weekdays == [0, 2, 4]
    assert res_multi2.due_date == date(2026, 12, 2)  # Wednesday today


def test_recurrence_monthly_and_ordinal(sample_refs):
    ref = date(2026, 12, 2)  # Wednesday
    parser = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=ref,
    )

    res_m = parser.parse("Pagare affitto ogni mese")
    assert res_m.title == "Pagare affitto"
    assert res_m.recurrence_rule is not None
    assert res_m.recurrence_rule.frequency == "monthly"
    assert res_m.recurrence_rule.interval == 1
    assert res_m.recurrence_rule.day_of_month == 2
    assert res_m.due_date == date(2026, 12, 2)

    res_nm = parser.parse("Controllo dentista ogni 6 mesi")
    assert res_nm.title == "Controllo dentista"
    assert res_nm.recurrence_rule is not None
    assert res_nm.recurrence_rule.frequency == "monthly"
    assert res_nm.recurrence_rule.interval == 6

    res_dom = parser.parse("Fatture ogni 15 del mese")
    assert res_dom.title == "Fatture"
    assert res_dom.recurrence_rule is not None
    assert res_dom.recurrence_rule.frequency == "monthly"
    assert res_dom.recurrence_rule.day_of_month == 15
    assert res_dom.due_date == date(2026, 12, 15)

    res_ord1 = parser.parse("Riunione ogni primo lunedì del mese")
    assert res_ord1.title == "Riunione"
    assert res_ord1.recurrence_rule is not None
    assert res_ord1.recurrence_rule.frequency == "monthly"
    assert res_ord1.recurrence_rule.ordinal == 1
    assert res_ord1.recurrence_rule.ordinal_weekday == 0
    assert res_ord1.due_date == date(2026, 12, 7)

    res_ord2 = parser.parse("Report ogni 2° venerdì del mese")
    assert res_ord2.title == "Report"
    assert res_ord2.recurrence_rule is not None
    assert res_ord2.recurrence_rule.ordinal == 2
    assert res_ord2.recurrence_rule.ordinal_weekday == 4
    assert res_ord2.due_date == date(2026, 12, 11)

    res_ord3 = parser.parse("Pulizia ogni 3 mer del mese")
    assert res_ord3.recurrence_rule is not None
    assert res_ord3.recurrence_rule.ordinal == 3
    assert res_ord3.recurrence_rule.ordinal_weekday == 2

    res_ord4 = parser.parse("Backup ogni quarto sabato del mese")
    assert res_ord4.recurrence_rule is not None
    assert res_ord4.recurrence_rule.ordinal == 4
    assert res_ord4.recurrence_rule.ordinal_weekday == 5

    res_last_wd = parser.parse("Retrospettiva ogni ultimo venerdì del mese")
    assert res_last_wd.title == "Retrospettiva"
    assert res_last_wd.recurrence_rule is not None
    assert res_last_wd.recurrence_rule.ordinal == -1
    assert res_last_wd.recurrence_rule.ordinal_weekday == 4
    assert res_last_wd.due_date == date(2026, 12, 25)

    res_last_day = parser.parse("Chiusura contabile ogni ultimo giorno del mese")
    assert res_last_day.title == "Chiusura contabile"
    assert res_last_day.recurrence_rule is not None
    assert res_last_day.recurrence_rule.frequency == "monthly"
    assert res_last_day.recurrence_rule.ordinal == -1
    assert res_last_day.recurrence_rule.ordinal_weekday is None
    assert res_last_day.due_date == date(2026, 12, 31)


def test_recurrence_yearly(sample_refs):
    ref = date(2026, 12, 2)
    parser = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=ref,
    )

    res_y = parser.parse("Rinnovo assicurazione ogni anno")
    assert res_y.title == "Rinnovo assicurazione"
    assert res_y.recurrence_rule is not None
    assert res_y.recurrence_rule.frequency == "yearly"
    assert res_y.recurrence_rule.interval == 1
    assert res_y.recurrence_rule.month_of_year == 12
    assert res_y.recurrence_rule.day_of_month == 2

    res_ny = parser.parse("Revisione auto ogni 2 anni")
    assert res_ny.title == "Revisione auto"
    assert res_ny.recurrence_rule is not None
    assert res_ny.recurrence_rule.frequency == "yearly"
    assert res_ny.recurrence_rule.interval == 2

    res_ym = parser.parse("Compleanno mamma ogni 15 marzo")
    assert res_ym.title == "Compleanno mamma"
    assert res_ym.recurrence_rule is not None
    assert res_ym.recurrence_rule.frequency == "yearly"
    assert res_ym.recurrence_rule.day_of_month == 15
    assert res_ym.recurrence_rule.month_of_year == 3
    assert res_ym.due_date == date(2027, 3, 15)


def test_recurrence_end_limits_and_combinations(sample_refs):
    ref = date(2026, 12, 2)  # Wednesday
    parser = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=ref,
    )

    # fino al DD/MM (rollover to 2027 since 15/06 < 2026-12-02)
    res1 = parser.parse("Corso inglese ogni lunedì #Studio !!2 alle 18:30 ~45m fino al 15/06")
    assert res1.title == "Corso inglese"
    assert res1.area_id == sample_refs["studio_id"]
    assert res1.priority == 2
    assert res1.due_time == time(18, 30)
    assert res1.estimated_minutes == 45
    assert res1.due_date == date(2026, 12, 7)
    assert res1.status == "active"
    assert res1.recurrence_rule is not None
    assert res1.recurrence_rule.frequency == "weekly"
    assert res1.recurrence_rule.weekdays == [0]
    assert res1.recurrence_rule.end_date == date(2027, 6, 15)

    # fino al DD/MM/YYYY and YYYY-MM-DD and DD mese [YYYY]
    res2 = parser.parse("Vitamine ogni giorno fino al 31/12/2026 per 10 volte")
    assert res2.title == "Vitamine"
    assert res2.recurrence_rule is not None
    assert res2.recurrence_rule.end_date == date(2026, 12, 31)
    assert res2.recurrence_rule.max_occurrences == 10

    res3 = parser.parse("Report ogni settimana fino al 2027-01-31 max 5 volte")
    assert res3.title == "Report"
    assert res3.recurrence_rule is not None
    assert res3.recurrence_rule.end_date == date(2027, 1, 31)
    assert res3.recurrence_rule.max_occurrences == 5

    res4 = parser.parse("Dieta ogni giorno fino al 20 gennaio")
    assert res4.title == "Dieta"
    assert res4.recurrence_rule is not None
    assert res4.recurrence_rule.end_date == date(2027, 1, 20)

    res5 = parser.parse("Dieta ogni giorno fino al 20 gennaio 2028")
    assert res5.title == "Dieta"
    assert res5.recurrence_rule is not None
    assert res5.recurrence_rule.end_date == date(2028, 1, 20)

    # Explicit due_date preserved, @attesa status override preserved
    res6 = parser.parse("Controllo ogni settimana 10/12 @attesa #Lavoro")
    assert res6.title == "Controllo"
    assert res6.due_date == date(2026, 12, 10)
    assert res6.status == "waiting_for"
    assert res6.recurrence_rule is not None
    assert res6.recurrence_rule.weekdays == [3]  # 2026-12-10 is Thursday

    # Past end_date yields due_date=None and warning
    res_past = parser.parse("Vecchio task ogni lunedì fino al 2026-11-01")
    assert res_past.title == "Vecchio task"
    assert res_past.due_date is None
    assert res_past.recurrence_rule is not None
    assert res_past.recurrence_rule.end_date == date(2026, 11, 1)
    assert res_past.status == "active"
    assert len(res_past.warnings) == 1


def test_unquoted_multiword_project_longest_match(sample_refs):
    ai_id = uuid.uuid4()
    ai_gov_id = uuid.uuid4()
    areas = [
        *sample_refs["areas"],
        AreaRef(id=ai_id, name="AI", slug="ai"),
    ]
    projects = [
        *sample_refs["projects"],
        ProjectRef(
            id=ai_gov_id,
            name="AI Governance",
            area_id=sample_refs["lavoro_id"],
            parent_id=None,
        ),
    ]
    parser = QuickAddParser(
        areas=areas,
        projects=projects,
        reference_date=date(2026, 12, 2),
    )

    # Unquoted multi-word project at end of text
    res1 = parser.parse("Implementare la funzionalità X #AI Governance")
    assert res1.title == "Implementare la funzionalità X"
    assert res1.project_id == ai_gov_id
    assert res1.project_name == "AI Governance"
    assert res1.area_id == sample_refs["lavoro_id"]
    assert res1.status == "active"
    assert res1.warnings == []

    # Unquoted Area/Project with spaces in the middle of the sentence
    res2 = parser.parse("Implementare #Lavoro/AI Governance per il cliente")
    assert res2.title == "Implementare per il cliente"
    assert res2.project_id == ai_gov_id
    assert res2.area_id == sample_refs["lavoro_id"]
    assert res2.warnings == []


def test_default_context_applied_and_overridden_by_tokens(sample_refs):
    parser = QuickAddParser(
        areas=sample_refs["areas"],
        projects=sample_refs["projects"],
        reference_date=date(2026, 12, 2),
    )

    # Default project sets project, area, and active status
    res_proj = parser.parse("Scrivere test", default_project_id=sample_refs["regali_id"])
    assert res_proj.project_id == sample_refs["regali_id"]
    assert res_proj.area_id == sample_refs["home_id"]
    assert res_proj.status == "active"

    # Explicit #Area overrides default_project_id
    res_override = parser.parse(
        "Scrivere test #Studio", default_project_id=sample_refs["regali_id"]
    )
    assert res_override.area_id == sample_refs["studio_id"]
    assert res_override.project_id is None

    # Default status waiting_for / someday_maybe preserved even with #Project
    res_wait = parser.parse("Risposta cliente #Lavoro", default_status="waiting_for")
    assert res_wait.area_id == sample_refs["lavoro_id"]
    assert res_wait.status == "waiting_for"

    # Explicit @someday overrides default_status="waiting_for"
    res_status_override = parser.parse(
        "Valutare idea @someday", default_status="waiting_for"
    )
    assert res_status_override.status == "someday_maybe"

    # Default due_date (Oggi view) sets due_date and active status
    res_today = parser.parse("Chiamare Marco", default_due_date=date(2026, 12, 2))
    assert res_today.due_date == date(2026, 12, 2)
    assert res_today.status == "active"
