import pytest
from io import BytesIO

from codex_backend_sdk import CodexBackendUnsupportedParameterError, ImageResponse, OpenAI


class FakeJSONResponse:
    def __init__(self, payload):
        self._payload = payload

    def json(self):
        return self._payload


class FakeImagesClient(OpenAI):
    def __init__(self):
        super().__init__(model="gpt-test")
        self.posts = []

    def _post_raw(self, path, **kwargs):
        self.posts.append((path, kwargs))
        return FakeJSONResponse({
            "created": 1,
            "data": [{"b64_json": "aW1hZ2U="}],
            "background": "opaque",
            "quality": "medium",
            "size": "1024x1024",
        })


def test_images_generate_posts_codex_payload_and_returns_typed_response():
    client = FakeImagesClient()

    response = client.images.generate(
        prompt="a cheerful blue robot",
        background="opaque",
        n=1,
        quality="medium",
        size="1024x1024",
        extra_body={"custom": {"enabled": True}},
        timeout=180,
    )

    assert isinstance(response, ImageResponse)
    assert response.data[0].b64_json == "aW1hZ2U="
    assert response.background == "opaque"
    assert client.posts == [
        (
            "/images/generations",
            {
                "body": {
                    "prompt": "a cheerful blue robot",
                    "model": "gpt-image-2",
                    "background": "opaque",
                    "n": 1,
                    "quality": "medium",
                    "size": "1024x1024",
                    "custom": {"enabled": True},
                },
                "headers": None,
                "params": None,
                "timeout": 180,
            },
        )
    ]


def test_images_edit_normalizes_urls_and_posts_codex_payload():
    client = FakeImagesClient()

    response = client.images.edit(
        image=[
            "data:image/png;base64,aW1hZ2U=",
            {"image_url": "https://example.test/reference.png"},
        ],
        prompt="add a red star",
        mask={"image_url": "data:image/png;base64,bWFzaw=="},
        quality="low",
        timeout=240,
    )

    assert isinstance(response, ImageResponse)
    assert client.posts == [
        (
            "/images/edits",
            {
                "body": {
                    "images": [
                        {"image_url": "data:image/png;base64,aW1hZ2U="},
                        {"image_url": "https://example.test/reference.png"},
                    ],
                    "prompt": "add a red star",
                    "model": "gpt-image-2",
                    "mask": {"image_url": "data:image/png;base64,bWFzaw=="},
                    "quality": "low",
                },
                "headers": None,
                "params": None,
                "timeout": 240,
            },
        )
    ]


@pytest.mark.parametrize(
    "mask, expected",
    [
        (
            "data:image/png;base64,bWFzaw==",
            {"image_url": "data:image/png;base64,bWFzaw=="},
        ),
        ({"file_id": "file-mask"}, {"file_id": "file-mask"}),
    ],
)
def test_images_edit_normalizes_mask_reference(mask, expected):
    client = FakeImagesClient()

    client.images.edit(
        image="data:image/png;base64,aW1hZ2U=",
        prompt="add a star",
        mask=mask,
    )

    assert client.posts[0][1]["body"]["mask"] == expected


@pytest.mark.parametrize(
    "mask",
    ["", {}, {"image_url": ""}, {"file_id": ""}, {"image_url": "url", "file_id": "file"}],
)
def test_images_edit_rejects_invalid_mask_references(mask):
    client = FakeImagesClient()

    with pytest.raises(ValueError, match="mask"):
        client.images.edit(
            image="data:image/png;base64,aW1hZ2U=",
            prompt="add a star",
            mask=mask,
        )


@pytest.mark.parametrize(
    "images, match",
    [
        ([], "at least one"),
        ([""], "non-empty"),
        ([{}], "image_url"),
    ],
)
def test_images_edit_rejects_invalid_images(images, match):
    client = FakeImagesClient()

    with pytest.raises(ValueError, match=match):
        client.images.edit(image=images, prompt="add a star")


def test_images_generate_uses_minimal_default_payload():
    client = FakeImagesClient()

    client.images.generate(prompt="a red flower")

    _, kwargs = client.posts[0]
    assert kwargs["body"] == {
        "prompt": "a red flower",
        "model": "gpt-image-2",
    }


def test_images_edit_accepts_official_binary_file_inputs():
    client = FakeImagesClient()
    source = BytesIO(b"png-source")
    source.name = "source.png"

    client.images.edit(
        image=source,
        mask=("mask.png", b"png-mask", "image/png"),
        prompt="add a star",
    )

    body = client.posts[0][1]["body"]
    assert body["images"] == [
        {"image_url": "data:image/png;base64,cG5nLXNvdXJjZQ=="}
    ]
    assert body["mask"] == {
        "image_url": "data:image/png;base64,cG5nLW1hc2s="
    }
    assert source.tell() == 0


def test_images_edit_accepts_official_sequence_of_file_inputs():
    client = FakeImagesClient()

    client.images.edit(
        image=(BytesIO(b"first"), BytesIO(b"second")),
        prompt="combine them",
        extra_headers={"x-test": "header"},
        extra_query={"preview": "1"},
    )

    _, options = client.posts[0]
    assert options["body"]["images"] == [
        {"image_url": "data:application/octet-stream;base64,Zmlyc3Q="},
        {"image_url": "data:application/octet-stream;base64,c2Vjb25k"},
    ]
    assert options["headers"] == {"x-test": "header"}
    assert options["params"] == {"preview": "1"}


@pytest.mark.parametrize("field", ["prompt", "model"])
def test_images_generate_rejects_empty_required_fields(field):
    client = FakeImagesClient()
    arguments = {"prompt": "a red flower", "model": "gpt-image-2"}
    arguments[field] = ""

    with pytest.raises(ValueError, match=field):
        client.images.generate(**arguments)


@pytest.mark.parametrize("method", ["generate", "edit"])
@pytest.mark.parametrize("value", ["user-123", "", None])
def test_images_safety_identifier_is_explicitly_unsupported(method, value):
    client = FakeImagesClient()
    kwargs = {"prompt": "a blue robot", "safety_identifier": value}
    if method == "edit":
        kwargs["image"] = b"image"
    call = getattr(client.images, method)
    if value is not None:
        with pytest.raises(CodexBackendUnsupportedParameterError, match="safety_identifier"):
            call(**kwargs)
        assert client.posts == []
    else:
        call(**kwargs)
        assert "safety_identifier" not in client.posts[0][1]["body"]
