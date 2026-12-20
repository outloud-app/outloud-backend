"""Tests must never read or write the developer's real provider data or budget."""
import pytest


@pytest.fixture(autouse=True)
def isolate_provider_state(monkeypatch,tmp_path):
    # Legacy HTTP fixtures stub the direct client. MCP contract tests select their own transport.
    monkeypatch.setenv("OUTLOUD_APIFY_TRANSPORT","direct")
    # Unit fixtures exercise request contracts without touching a real account.
    # Dedicated native_access tests override this and test the preflight boundary.
    for name in ('OUTLOUD_REDDIT_COLLECTOR','OUTLOUD_DESKTOP_MEDIA',
                 'APIFY_TOKEN', 'GEMINI_API_KEY', 'X_BEARER_TOKEN', 'OUTLOUD_X_BEARER_TOKEN', 'OUTLOUD_PAID_RESEARCH', 'OUTLOUD_MEDIA_START_ALLOWED',
                 'OUTLOUD_MEDIA_SEARCH_ALLOWED', 'OUTLOUD_CONVERSATION_START_ALLOWED'):
        monkeypatch.delenv(name, raising=False)
    import native_access
    monkeypatch.setattr(native_access,'require',lambda:None)
    monkeypatch.setenv('OUTLOUD_PROVIDER_CACHE',str(tmp_path/'provider-media.sqlite3'))
    monkeypatch.setenv('OUTLOUD_BUDGET_DB',str(tmp_path/'provider-budget.sqlite3'))
    monkeypatch.setenv('OUTLOUD_GEMINI_REQUESTS_PER_MINUTE','0')
    monkeypatch.setenv('OUTLOUD_GEMINI_TOKENS_PER_MINUTE','0')
