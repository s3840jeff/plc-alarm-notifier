import pytest
from unittest.mock import MagicMock
from core.alarm_engine import AlarmEngine


@pytest.fixture
def alarm_configs():
    return [{
        'id': 'ALM-001',
        'description': '測試警報',
        'device': 'D',
        'address': 100,
        'trigger_condition': {'operator': 'eq', 'value': 2},
        'recover_condition': {'operator': 'eq', 'value': 1},
        'severity': 'critical',
        'notifiers': ['discord'],
    }]


@pytest.fixture
def site_config():
    return {'id': 'TEST-001', 'name': '測試站點'}


@pytest.fixture
def engine(alarm_configs, site_config):
    driver = MagicMock()
    return AlarmEngine(driver, alarm_configs, site_config)


@pytest.fixture
def error_code_csv(tmp_path):
    path = tmp_path / "error_codes.csv"
    path.write_text(
        "code,message,note\n"
        "025,捲門開啟逾時,逾時時間15秒\n",
        encoding="utf-8",
    )
    return path
