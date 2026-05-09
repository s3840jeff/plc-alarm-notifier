import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timezone
from core.event import AlarmEvent, AlarmState, Severity
from notifiers.discord_notifier import DiscordNotifier


@pytest.fixture
def alarm_event():
    return AlarmEvent(
        alarm_id="ALM-001",
        description="測試警報",
        site_id="TEST-001",
        site_name="測試站點",
        device="D",
        address=100,
        value=2,
        severity=Severity.CRITICAL,
        state=AlarmState.TRIGGERED,
        triggered_at=datetime(2025, 6, 1, 12, 0, 0, tzinfo=timezone.utc),
    )


@pytest.mark.asyncio
async def test_discord_sends_correct_payload(alarm_event):
    config = {'webhook_url': 'https://discord.com/api/webhooks/test/token', 'mention_role_id': ''}
    notifier = DiscordNotifier(config)

    mock_response = MagicMock()
    mock_response.status = 204
    mock_response.__aenter__ = AsyncMock(return_value=mock_response)
    mock_response.__aexit__ = AsyncMock(return_value=False)

    mock_session = MagicMock()
    mock_session.post.return_value = mock_response
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)

    with patch('notifiers.discord_notifier.aiohttp.ClientSession', return_value=mock_session):
        result = await notifier.send(alarm_event)

    assert result is True
    call_kwargs = mock_session.post.call_args
    payload = call_kwargs.kwargs['json']
    assert "ALM-001" in payload['embeds'][0]['title']
    assert payload['embeds'][0]['color'] == 0xFF0000


@pytest.mark.asyncio
async def test_discord_retry_on_failure(alarm_event):
    config = {'webhook_url': 'https://discord.com/api/webhooks/test/token', 'mention_role_id': ''}
    notifier = DiscordNotifier(config)
    notifier.send = AsyncMock(side_effect=[False, False, True])

    result = await notifier.send_with_retry(alarm_event, max_retry=3)
    assert result is True
    assert notifier.send.call_count == 3


@pytest.mark.asyncio
async def test_discord_gives_up_after_max_retry(alarm_event):
    config = {'webhook_url': 'https://discord.com/api/webhooks/test/token'}
    notifier = DiscordNotifier(config)
    notifier.send = AsyncMock(return_value=False)

    result = await notifier.send_with_retry(alarm_event, max_retry=2)
    assert result is False
