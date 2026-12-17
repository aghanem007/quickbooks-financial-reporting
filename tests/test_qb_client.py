from unittest.mock import Mock

import pytest
import requests

import qb_client as qb


def response(status=200, **kwargs):
    return Mock(status_code=status, headers={}, json=Mock(return_value=kwargs))


@pytest.fixture
def client(monkeypatch, tmp_path):
    for k, v in {
        "CLIENT_ID": "app",
        "CLIENT_SECRET": "secret",
        "REALM_ID": "123",
        "ACCESS_TOKEN": "old",
        "REFRESH_TOKEN": "refresh",
        "QB_ENV": "sandbox",
    }.items():
        monkeypatch.setenv(k, v)
    store = {}
    monkeypatch.setattr(qb.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(qb.keyring, "get_password", lambda s, k: store.get(k))
    monkeypatch.setattr(qb.keyring, "set_password", lambda s, k, v: store.update({k: v}))
    monkeypatch.setattr(qb.time, "sleep", Mock())
    obj = qb.QBClient()
    obj.session = Mock()
    return obj


def test_rotate(client):
    client.session.get.side_effect = [response(401), response(CompanyInfo={"CompanyName": "Test"})]
    client.session.post.return_value = response(access_token="new", refresh_token="next")
    assert client.company() == "Test"
    assert client.session.get.call_args.kwargs["headers"]["Authorization"] == "Bearer new"
    assert qb.QBClient()._tokens() == "new"
    assert client._tokens(expired="old") == "new"
    client._tokens(expired="new")
    assert client.session.post.call_args.kwargs["data"]["refresh_token"] == "next"


@pytest.mark.parametrize("bad", [response(403), response(access_token="new")])
def test_bad_refresh(client, bad, monkeypatch):
    monkeypatch.delenv("ACCESS_TOKEN")
    client.session.post.return_value = bad
    with pytest.raises(qb.ReportError):
        client.company()
    client.session.get.assert_not_called()


@pytest.mark.parametrize(
    "failure", [response(503), response(429), requests.Timeout(), requests.ConnectionError()]
)
def test_retry(client, failure):
    client.session.get.side_effect = [failure, response(CompanyInfo={"CompanyName": "OK"})]
    assert client.company() == "OK"
    qb.time.sleep.assert_called_once()


@pytest.mark.parametrize("status,attempts", [(401, 2), (403, 1), (400, 1), (500, 4), (200, 1)])
def test_failures(client, status, attempts, caplog):
    client.session.get.return_value = response(status, Fault="private")
    client.session.post.return_value = response(access_token="new", refresh_token="next")
    with pytest.raises(qb.ReportError):
        client.company()
    assert client.session.get.call_count == attempts
    assert "private" not in caplog.text


def test_timeout(client):
    client.session.get.side_effect = requests.Timeout()
    with pytest.raises(qb.ReportError):
        client.company()
    assert client.session.get.call_count == 4


@pytest.mark.parametrize("name", ["CashFlow", "BalanceSheet", "ProfitAndLoss"])
def test_params(client, period, name):
    client.session.get.return_value = response()
    client.report(name, *period, "cash")
    args = client.session.get.call_args
    assert (
        args.args[0] == f"https://sandbox-quickbooks.api.intuit.com/v3/company/123/reports/{name}"
    )
    params = args.kwargs["params"]
    assert params["end_date"] == period[1]
    assert params.get("accounting_method") == ("Cash" if name != "CashFlow" else None)


@pytest.mark.parametrize(
    "key", ["REALM_ID", "QB_ENV", "CLIENT_ID", "CLIENT_SECRET", "REFRESH_TOKEN"]
)
def test_config(client, key, monkeypatch):
    monkeypatch.setenv(key, "")
    with pytest.raises(qb.ReportError):
        qb.QBClient()._tokens()
