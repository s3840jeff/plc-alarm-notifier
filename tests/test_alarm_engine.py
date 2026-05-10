import pytest
from core.event import AlarmState
from core.alarm_engine import AlarmEngine
from unittest.mock import MagicMock


@pytest.mark.asyncio
async def test_trigger_fires_once(engine):
    """同一次警報只發送一次通知"""
    events = []
    engine.on_event(lambda e: events.append(e))
    engine._evaluate(engine._configs[0], value=2)
    engine._evaluate(engine._configs[0], value=2)
    assert len(events) == 1
    assert events[0].state == AlarmState.TRIGGERED


@pytest.mark.asyncio
async def test_recover_fires_after_trigger(engine):
    """恢復通知應在觸發後才發送"""
    events = []
    engine.on_event(lambda e: events.append(e))
    engine._evaluate(engine._configs[0], value=2)
    engine._evaluate(engine._configs[0], value=1)
    assert len(events) == 2
    assert events[1].state == AlarmState.RECOVERED


@pytest.mark.asyncio
async def test_no_recover_without_trigger(engine):
    """未觸發前收到恢復值不應發送通知"""
    events = []
    engine.on_event(lambda e: events.append(e))
    engine._evaluate(engine._configs[0], value=1)
    assert len(events) == 0


@pytest.mark.parametrize("op,a,b,expected", [
    ('eq', 2, 2, True),
    ('ne', 2, 1, True),
    ('gt', 3, 2, True),
    ('lt', 1, 2, True),
    ('gte', 2, 2, True),
    ('lte', 2, 3, True),
    ('eq', 1, 2, False),
])
def test_operators(engine, op, a, b, expected):
    op_fn = engine.OPERATORS[op]
    assert op_fn(a, b) == expected


def test_event_has_target_notifiers(engine):
    """觸發事件應包含 notifiers 清單"""
    events = []
    engine.on_event(lambda e: events.append(e))
    engine._evaluate(engine._configs[0], value=2)
    assert events[0].target_notifiers == ['discord']


def test_error_code_value_uses_csv_description(alarm_configs, site_config, error_code_csv):
    alarm_configs[0]['trigger_condition'] = {'operator': 'gt', 'value': 0}
    alarm_configs[0]['recover_condition'] = {'operator': 'eq', 'value': 0}
    alarm_configs[0]['error_codes'] = {
        'path': str(error_code_csv),
        'width': 3,
        'alarm_id_prefix': 'ERR',
    }
    engine = AlarmEngine(MagicMock(), alarm_configs, site_config)
    events = []
    engine.on_event(lambda e: events.append(e))

    engine._evaluate(engine._configs[0], value=25)

    assert events[0].alarm_id == 'ERR-025'
    assert events[0].description == '捲門開啟逾時｜逾時時間15秒'


def test_error_code_value_change_fires_new_event(alarm_configs, site_config, error_code_csv):
    alarm_configs[0]['trigger_condition'] = {'operator': 'gt', 'value': 0}
    alarm_configs[0]['recover_condition'] = {'operator': 'eq', 'value': 0}
    alarm_configs[0]['fire_on_value_change'] = True
    alarm_configs[0]['error_codes'] = {'path': str(error_code_csv), 'width': 3}
    engine = AlarmEngine(MagicMock(), alarm_configs, site_config)
    events = []
    engine.on_event(lambda e: events.append(e))

    engine._evaluate(engine._configs[0], value=25)
    engine._evaluate(engine._configs[0], value=26)

    assert [event.alarm_id for event in events] == ['ERR-025', 'ERR-026']
