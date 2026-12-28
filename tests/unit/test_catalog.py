import httpx
import pytest

from pevok.providers.catalog import discover, download


@pytest.mark.parametrize(
    "provider,path,header,reply",
    [
        (
            "google_genai",
            "/v1beta/models",
            "x-goog-api-key",
            {
                "models": [
                    {"name": "models/example", "supportedGenerationMethods": ["generateContent"]}
                ]
            },
        ),
        ("anthropic", "/v1/models", "x-api-key", {"data": [{"id": "example"}]}),
        ("openai", "/v1/models", "authorization", {"data": [{"id": "example"}]}),
        ("openrouter", "/api/v1/models", "authorization", {"data": [{"id": "example"}]}),
    ],
)
async def test_real_lists(provider, path, header, reply):
    def respond(request):
        if provider == "openrouter" and request.url.path == "/api/v1/key":
            assert request.headers[header] == "Bearer private"
            return httpx.Response(200, json={"data": {}})
        assert request.url.path == path
        assert request.headers[header].endswith("private")
        assert "private" not in str(request.url)
        return httpx.Response(200, json=reply)

    found = await discover(provider, "private", None, transport=httpx.MockTransport(respond))
    assert found.models == ["example"]


async def test_no_redirect():
    def respond(request):
        assert request.url.host == "api.openai.com"
        return httpx.Response(302, headers={"location": "https://elsewhere.example"})

    assert (await discover("openai", "private", None, transport=httpx.MockTransport(respond))).error


async def test_ollama_stream_error_is_not_success():
    def respond(request):
        assert request.url.path == "/api/pull"
        return httpx.Response(
            200,
            text='{"total":100,"completed":45}\n{"error":"requires a newer version of Ollama"}\n',
        )

    events = [event async for event in download(transport=httpx.MockTransport(respond))]
    assert events[0]["completed"] == 45
    assert events[-1] == {"error": "upgrade"}


async def test_public_model_list_does_not_prove_an_openrouter_key_works():
    def respond(request):
        if request.url.path.endswith("/key"):
            return httpx.Response(401)
        return httpx.Response(200, json={"data": []})

    found = await discover("openrouter", "private", None, transport=httpx.MockTransport(respond))
    assert found.error == "key"


async def test_ollama_empty_and_ready(monkeypatch):
    monkeypatch.setenv("OLLAMA_HOST", "http://other.test:11434")
    models = []

    def respond(request):
        assert "authorization" not in request.headers
        return httpx.Response(200, json={"models": models})

    transport = httpx.MockTransport(respond)
    empty = await discover("ollama", "", None, transport=transport)
    assert empty.state == "empty" and empty.memory is None and empty.free is None
    models.append({"name": "installed"})
    assert (await discover("ollama", "", None, transport=transport)).models == ["installed"]
