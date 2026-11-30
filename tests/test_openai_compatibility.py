"""Guard the additive compatibility contract with the current OpenAI SDK."""

import inspect
import sys
from importlib import import_module

import openai
import pytest
from openai.resources.audio.transcriptions import Transcriptions as OpenAITranscriptions
from openai.resources.embeddings import Embeddings as OpenAIEmbeddings
from openai.resources.files import Files as OpenAIFiles
from openai.resources.images import Images as OpenAIImages
from openai.resources.models import Models as OpenAIModels
from openai.resources.responses.responses import Responses as OpenAIResponses

from codex_backend_sdk.resources.images import Images
from codex_backend_sdk.resources.realtime import Live, LiveSideband
from codex_backend_sdk.resources.files import Files
from codex_backend_sdk.resources.models import Models
from codex_backend_sdk.resources.openai_oauth import AudioTranscriptions, Embeddings
from codex_backend_sdk.resources.responses import Responses

try:
    from openai.resources.live.live import Live as OpenAILive
    from openai.resources.live.sideband import Sideband as OpenAILiveSideband
except ImportError:  # openai-python's Live resource requires Python 3.10+
    OpenAILive = None
    OpenAILiveSideband = None


def _parameters(method):
    return set(inspect.signature(method).parameters) - {"self"}


COMMON_SURFACES = [
    ("responses.create", Responses.create, OpenAIResponses.create),
    ("responses.parse", Responses.parse, OpenAIResponses.parse),
    ("responses.compact", Responses.compact, OpenAIResponses.compact),
    ("models.list", Models.list, OpenAIModels.list),
    ("models.retrieve", Models.retrieve, OpenAIModels.retrieve),
    ("images.generate", Images.generate, OpenAIImages.generate),
    ("images.edit", Images.edit, OpenAIImages.edit),
    ("embeddings.create", Embeddings.create, OpenAIEmbeddings.create),
    ("files.create", Files.create, OpenAIFiles.create),
    (
        "audio.transcriptions.create",
        AudioTranscriptions.create,
        OpenAITranscriptions.create,
    ),
]
if OpenAILive is not None and OpenAILiveSideband is not None:
    COMMON_SURFACES.extend(
        [
            ("live.create", Live.create, OpenAILive.create),
            ("live.sideband.connect", LiveSideband.connect, OpenAILiveSideband.connect),
        ]
    )


@pytest.mark.parametrize(
    "surface, backend_method, official_method",
    COMMON_SURFACES,
)
@pytest.mark.parametrize("async_surface", [False, True], ids=["sync", "async"])
def test_common_surfaces_accept_every_official_parameter(
    surface, backend_method, official_method, async_surface
):
    if async_surface:
        backend_method = _async_method(backend_method)
        official_method = _async_method(official_method)
    missing = _parameters(official_method) - _parameters(backend_method)
    assert not missing, (
        f"{surface} is missing parameters added by openai-python {openai.__version__}: "
        f"{', '.join(sorted(missing))}"
    )

    backend_parameters = inspect.signature(backend_method).parameters
    official_parameters = inspect.signature(official_method).parameters
    newly_required = {
        name
        for name in official_parameters
        if name != "self"
        and official_parameters[name].default is not inspect.Parameter.empty
        and backend_parameters[name].default is inspect.Parameter.empty
    }
    assert not newly_required, (
        f"{surface} makes optional official parameters mandatory: "
        f"{', '.join(sorted(newly_required))}"
    )


def _async_method(method):
    module_name = method.__module__.replace(
        "codex_backend_sdk.resources.", "codex_backend_sdk.async_resources."
    )
    class_name, method_name = method.__qualname__.split(".")
    return getattr(getattr(import_module(module_name), f"Async{class_name}"), method_name)


def test_compatibility_baseline_uses_audited_openai_sdk():
    if sys.version_info < (3, 10):
        pytest.skip("The current audited openai-python baseline requires Python 3.10+")
    version = tuple(int(part) for part in openai.__version__.split(".")[:3])
    assert version >= (3, 59, 0)


@pytest.mark.parametrize("async_surface", [False, True], ids=["sync", "async"])
def test_compact_handles_safety_identifier_before_transport(monkeypatch, async_surface):
    import asyncio

    from codex_backend_sdk import AsyncOpenAI, CodexBackendUnsupportedParameterError, OpenAI

    class ReachedTransport(Exception):
        pass

    def post(path, *, body, **kwargs):
        assert path == "/responses"
        assert body["input"][-1] == {"type": "compaction_trigger"}
        assert "safety_identifier" not in body
        raise ReachedTransport

    client = AsyncOpenAI(model="test-model") if async_surface else OpenAI(model="test-model")
    monkeypatch.setattr(client, "_post", post)

    def compact(**kwargs):
        result = client.responses.compact(input=[], **kwargs)
        return asyncio.run(result) if async_surface else result

    with pytest.raises(CodexBackendUnsupportedParameterError, match="safety_identifier"):
        compact(safety_identifier="opaque-id")
    with pytest.raises(ReachedTransport):
        compact(safety_identifier=None)
    with pytest.raises(ReachedTransport):
        compact()
