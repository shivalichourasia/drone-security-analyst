"""QA 2 - alert rules, incl. the 'alert triggered at midnight' scenario from the brief."""
from drone_agent import Config, Severity, SecurityAnalystAgent


def alerts_for(mf, *frames, cfg=None):
    a = SecurityAnalystAgent(config=cfg)
    res = [r for f in frames for r in [a.process_frame(f)]]
    return [al for r in res for al in r.alerts]


def test_midnight_loitering_alert_matches_expected_output(mf):
    al = alerts_for(mf, mf(1, "00:01", "Person loitering near main gate"))
    assert len(al) == 1
    assert al[0].severity == Severity.HIGH
    assert al[0].message.startswith("Person loitering at main gate, 00:01")


def test_same_event_at_noon_is_not_high(mf):
    assert alerts_for(mf, mf(1, "12:00", "Person loitering near main gate")) == []


def test_daytime_loitering_needs_dwell(mf):
    al = alerts_for(mf, mf(1, "12:00", "Person loitering near main gate"),
                    mf(2, "12:03", "Person loitering near main gate"))
    assert [a.severity for a in al] == [Severity.MEDIUM]


def test_night_window_boundaries():
    c = Config()
    from datetime import datetime
    assert c.is_night(datetime(2026, 1, 1, 22, 0)) and c.is_night(datetime(2026, 1, 1, 5, 59))
    assert not c.is_night(datetime(2026, 1, 1, 6, 0)) and not c.is_night(datetime(2026, 1, 1, 21, 59))


def test_cooldown_suppresses_duplicate_alerts(mf):
    al = alerts_for(mf, mf(1, "00:01", "Person loitering near main gate"),
                    mf(2, "00:03", "Person loitering near main gate"),
                    mf(3, "00:20", "Person loitering near main gate"))
    assert len(al) == 2            # 00:01 and 00:20 (outside the 10-minute cooldown)


def test_unknown_vehicle_after_hours_but_known_vehicle_ok(mf):
    unk = alerts_for(mf, mf(1, "23:30", "Grey Nissan SUV parked near back gate"))
    assert [a.rule for a in unk] == ["UNKNOWN_VEHICLE_AFTER_HOURS"]
    assert alerts_for(mf, mf(1, "23:30", "Blue Ford F150 parked at garage")) == []


def test_unknown_vehicle_in_daytime_is_fine(mf):
    assert alerts_for(mf, mf(1, "13:00", "Grey Nissan SUV parked near back gate")) == []


def test_perimeter_breach_is_critical_even_in_daytime(mf):
    al = alerts_for(mf, mf(1, "13:00", "Person climbing north fence"))
    assert al[0].severity == Severity.CRITICAL and al[0].rule == "PERIMETER_BREACH"


def test_weapon_critical_tool_high(mf):
    assert alerts_for(mf, mf(1, "13:00", "Person carrying a knife near garage"))[0].severity == Severity.CRITICAL
    assert alerts_for(mf, mf(1, "13:00", "Person with crowbar near garage"))[0].severity == Severity.HIGH


def test_hazard_alert(mf):
    al = alerts_for(mf, mf(1, "13:00", "Smoke rising near storage shed"))
    assert al[0].rule == "HAZARD" and al[0].severity == Severity.CRITICAL


def test_restricted_zone_day_vs_night(mf):
    day = alerts_for(mf, mf(1, "13:00", "Person walking near storage shed"))
    night = alerts_for(mf, mf(1, "23:00", "Person walking near storage shed"))
    assert day[0].severity == Severity.MEDIUM and night[0].severity == Severity.HIGH


def test_repeat_vehicle_alert_on_second_entry_only(mf):
    al = alerts_for(mf, mf(1, "08:15", "Blue Ford F150 enters through main gate"),
                    mf(2, "08:17", "Blue Ford F150 parked at garage"),
                    mf(3, "09:40", "Blue Ford F150 exits through main gate"),
                    mf(4, "11:58", "Blue Ford F150 enters through main gate"))
    assert [a.rule for a in al] == ["REPEAT_VISITOR"]
    assert "2 times today" in al[0].message and al[0].severity == Severity.INFO


def test_repeat_count_resets_next_day(mf):
    a = SecurityAnalystAgent()
    a.process_frame(mf(1, "08:00", "Blue Ford F150 enters through main gate", day="2026-12-02"))
    r = a.process_frame(mf(2, "08:00", "Blue Ford F150 enters through main gate", day="2026-12-03"))
    assert r.alerts == []


def test_telemetry_rules(mf):
    low = alerts_for(mf, mf(1, "10:00", "Empty driveway", battery=15))
    crit = alerts_for(mf, mf(1, "10:00", "Empty driveway", battery=5))
    alt = alerts_for(mf, mf(1, "10:00", "Empty driveway", altitude=99))
    geo = alerts_for(mf, mf(1, "10:00", "Empty driveway", x=500, y=10))
    assert low[0].rule == "BATTERY_LOW" and crit[0].rule == "BATTERY_CRITICAL"
    assert alt[0].rule == "ALTITUDE_VIOLATION" and geo[0].rule == "GEOFENCE_BREACH"


def test_every_alert_has_a_recommendation(demo):
    assert all(a["recommendation"] for a in demo.all_alerts())


def test_config_is_respected(mf):
    cfg = Config(known_vehicles=frozenset())            # nothing is "known"
    al = alerts_for(mf, mf(1, "23:30", "Blue Ford F150 parked at garage"), cfg=cfg)
    assert al and al[0].rule == "UNKNOWN_VEHICLE_AFTER_HOURS"
