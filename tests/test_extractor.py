"""QA 1 - perception: are objects extracted and logged correctly?"""
from drone_agent.extractor import RuleBasedExtractor

ex = RuleBasedExtractor()


def run(mf, desc, loc="garage"):
    return ex.extract(mf(1, "12:00", desc, loc))


def test_truck_logged_correctly(mf):
    d = run(mf, "Blue Ford F150 spotted at garage")[0]
    assert (d.kind, d.label, d.display) == ("vehicle", "blue ford f150", "Blue Ford F150")
    assert (d.color, d.make, d.model, d.subtype, d.zone) == ("blue", "ford", "f150", "truck", "garage")


def test_hyphenated_model(mf):
    assert run(mf, "Blue Ford F-150 parked")[0].label == "blue ford f150"


def test_generic_vehicle_without_make(mf):
    d = run(mf, "White van stops at main gate")[0]
    assert d.label == "white van" and d.subtype == "van" and d.zone == "main gate"


def test_activity_detection(mf):
    assert run(mf, "Blue Ford F150 enters through main gate")[0].activity == "enter"
    assert run(mf, "Red sedan leaving driveway")[0].activity == "exit"
    assert run(mf, "Person lurking near back door")[0].activity == "loiter"
    assert run(mf, "Person climbing north fence")[0].activity == "climb"


def test_count_words(mf):
    assert len(run(mf, "Two people walking along driveway")) == 2
    assert len(run(mf, "Three persons near garage")) == 3


def test_multiple_objects_separated_by_semicolon(mf):
    ds = run(mf, "Red sedan parked at driveway; person walking near garage")
    assert {(d.kind, d.zone, d.activity) for d in ds} == {("vehicle", "driveway", "park"), ("person", "garage", "walk")}


def test_negation_produces_no_detection(mf):
    assert run(mf, "Main gate clear, no person visible") == []
    assert run(mf, "Empty driveway") == []


def test_zone_falls_back_to_telemetry(mf):
    assert run(mf, "Person walking", loc="parking lot")[0].zone == "parking lot"


def test_zone_alias_and_earliest_mention(mf):
    assert run(mf, "Person at front gate")[0].zone == "main gate"
    assert run(mf, "Delivery person walking from main gate to front door")[0].zone == "main gate"


def test_attributes_and_hazards(mf):
    d = run(mf, "Person with crowbar and backpack near back door")[0]
    assert {"crowbar", "backpack"} <= set(d.attributes)
    assert run(mf, "Smoke rising near storage shed")[0].kind == "hazard"


def test_color_alone_is_not_a_vehicle(mf):
    assert run(mf, "Red light blinking on gate post") == []
