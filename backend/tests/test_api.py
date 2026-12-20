from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path

import pytest
import qrcode
import yaml
import zxingcpp
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator, FormatChecker
from PIL import Image
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app import main
from backend.app.config import ROOT, Settings
from backend.app.main import create_app

ADMIN = "/api/v1/containers"
PUBLIC = "/api/v1/public/containers"
KEY = {"X-API-Key": "test-key"}
BASE = "https://groups.example.test"


@pytest.fixture
def settings(tmp_path):
    return Settings(KEY["X-API-Key"], BASE, tmp_path)


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as http:
        yield http


def assert_error(response, status, code):
    assert response.status_code == status, response.text
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json()["error"]["code"] == code


def validate_schema(data, name):
    contract = yaml.safe_load((ROOT / "api/openapi.yaml").read_text(encoding="utf-8"))
    schema = {"$ref": f"#/components/schemas/{name}", "components": contract["components"]}
    Draft202012Validator(schema, format_checker=FormatChecker()).validate(data)


def make_container(client, **data):
    response = client.post(ADMIN, json={"name": "  机器人交流群  ", **data}, headers=KEY)
    assert response.status_code == 201, response.text
    result = response.json()
    assert response.headers["Location"] == f"{ADMIN}/{result['id']}"
    assert response.headers["Cache-Control"] == "no-store"
    validate_schema(result, "Container")
    return result


def qr_bytes(text="https://example.com/group"):
    output = BytesIO()
    qrcode.make(text).save(output, format="PNG")
    return output.getvalue()


def upload(client, id, data, name="sample.png"):
    return client.put(f"{ADMIN}/{id}/qr-image", headers=KEY, files={"file": (name, data)})


def test_contract_and_auth(client):
    runtime = client.get("/openapi.json").json()
    assert runtime["servers"].pop(0)["url"] == "/"
    assert runtime == yaml.safe_load((ROOT / "api/openapi.yaml").read_text(encoding="utf-8"))
    docs = client.get("/qrcode/docs")
    assert docs.status_code == 200 and "/openapi.json" in docs.text
    for path, operations in runtime["paths"].items():
        if path.startswith(PUBLIC):
            assert operations["get"]["security"] == []
            continue
        for method in operations.keys() - {"parameters"}:
            path_with_id = path.replace("{id}", "1")
            for headers in ({}, {"X-API-Key": "wrong"}):
                response = client.request(method, path_with_id, headers=headers, content=b"{")
                assert_error(response, 401, "UNAUTHORIZED")
                assert response.headers["WWW-Authenticate"] == 'ApiKey realm="management"'
    assert_error(client.get("/api/v1/missing"), 404, "NOT_FOUND")
    assert_error(client.get(f"{PUBLIC}/not-a-code"), 404, "NOT_FOUND")


def test_frontend_routes(settings, monkeypatch, tmp_path):
    dist = tmp_path / "dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    (dist / "index.html").write_text('<div id="root"></div>', encoding="utf-8")
    (assets / "index.js").write_text("export {};", encoding="utf-8")
    monkeypatch.setattr(main, "DIST", dist)

    with TestClient(create_app(settings)) as client:
        item = make_container(client)
        group = f"/qrcode/g/{item['code']}"
        for path in ("/", "/qrcode", "/qrcode/"):
            response = client.get(path, follow_redirects=False)
            assert response.status_code == 307
            assert response.headers["Location"] == "/qrcode/admin"
        for path in ("/admin", f"/admin/containers/{item['id']}", "/docs"):
            response = client.get(path, follow_redirects=False)
            assert response.status_code == 307
            assert response.headers["Location"] == f"/qrcode{path}"
        for path in ("/qrcode/admin", f"/qrcode/admin/containers/{item['id']}", group):
            response = client.get(path)
            assert response.status_code == 200
            assert response.text == '<div id="root"></div>'
        assert client.get("/qrcode/g/not-a-code").status_code == 404
        assert client.get("/qrcode/assets/index.js").text == "export {};"
        response = client.get(f"/g/{item['code']}", follow_redirects=False)
        assert response.status_code == 307
        assert response.headers["Location"] == group


def test_missing_configuration(tmp_path, monkeypatch):
    monkeypatch.setenv("MANAGEMENT_API_KEY", "")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    with pytest.raises(RuntimeError, match="MANAGEMENT_API_KEY"):
        with TestClient(create_app()):
            pass
    assert not (tmp_path / "app.db").exists()


def test_crud_entry_and_validation(client):
    for data in ({}, {"name": " \t "}, {"name": "名" * 101}, {"name": 123},
                 {"name": "有效", "title": None}, {"name": "有效", "description": "字" * 501}):
        assert_error(client.post(ADMIN, headers=KEY, json=data), 422, "VALIDATION_ERROR")
    first, second = make_container(client), make_container(client)
    assert first["name"] == first["title"] == "机器人交流群"
    assert first["id"] != second["id"] and first["code"] != second["code"]
    assert first["public_url"] == f"{BASE}/qrcode/g/{first['code']}"
    page = client.get(ADMIN, headers=KEY, params={"page_size": 1}).json()
    validate_schema(page, "ContainerPage")
    assert page == {"items": [second], "page": 1, "page_size": 1, "total": 2}
    assert client.get(ADMIN, headers=KEY, params={"page": 10}).json()["items"] == []
    assert_error(client.get(ADMIN, headers=KEY, params={"page_size": 101}), 422, "VALIDATION_ERROR")
    assert_error(client.get(f"{ADMIN}/9007199254740992", headers=KEY), 422, "VALIDATION_ERROR")

    detail = f"{ADMIN}/{first['id']}"
    for data in ({}, {"title": None}, {"name": None}, {"code": second["code"]}, {"status": "paused"}):
        assert_error(client.patch(detail, headers=KEY, json=data), 422, "VALIDATION_ERROR")
    assert_error(client.patch(detail, headers=KEY, content=b"{"), 422, "VALIDATION_ERROR")
    unchanged = client.patch(detail, headers=KEY, json={"name": first["name"]}).json()
    assert unchanged["updated_at"] == first["updated_at"]
    updated = client.patch(detail, headers=KEY, json={"name": "新名称", "description": "<b>说明</b>"}).json()
    assert updated["title"] == first["title"]
    assert updated["public_url"] == first["public_url"]
    assert updated["updated_at"] > first["updated_at"]
    query = f"{PUBLIC}/{first['code']}"
    shown = client.get(query).json()
    validate_schema(shown, "PublicContainer")
    assert shown["display_state"] == "empty" and shown["qr_image_url"] is None
    assert_error(client.get(f"{detail}/qr-image", headers=KEY), 404, "QR_IMAGE_NOT_FOUND")
    response = client.get(first["entry_qr_url"], headers={**KEY, "Host": "wrong.example"})
    assert response.headers["Content-Type"] == "image/png"
    assert first["code"] in response.headers["Content-Disposition"]
    assert zxingcpp.read_barcode(Image.open(BytesIO(response.content))).text == first["public_url"]

    deleted = client.delete(detail, headers=KEY)
    assert deleted.status_code == 204 and deleted.content == b""
    assert_error(client.get(detail, headers=KEY), 404, "NOT_FOUND")
    assert_error(client.get(query), 404, "NOT_FOUND")
    assert [item["id"] for item in client.get(ADMIN, headers=KEY).json()["items"]] == [second["id"]]
    assert make_container(client)["code"] != first["code"]


def test_upload_replace_visibility_and_restart(client, settings):
    item = make_container(client)
    detail = f"{ADMIN}/{item['id']}"
    public_path = f"{PUBLIC}/{item['code']}"
    original, changed = qr_bytes(), qr_bytes("https://example.com/new-group")
    saved = upload(client, item["id"], original, "../../fake.svg").json()
    validate_schema(saved, "Container")
    assert saved["public_url"] == item["public_url"]
    shown = client.get(public_path).json()
    validate_schema(shown, "PublicContainer")
    first_image = shown["qr_image_url"]
    assert client.get(first_image).content == original
    assert client.get(saved["current_qr_image_url"], headers=KEY).content == original
    assert client.get(first_image).headers["X-Content-Type-Options"] == "nosniff"
    updated = upload(client, item["id"], changed).json()
    assert updated["qr_updated_at"] > saved["qr_updated_at"]
    new_image = client.get(public_path).json()["qr_image_url"]
    assert new_image != first_image
    assert_error(client.get(first_image), 404, "NOT_FOUND")
    assert_error(client.get(f"{public_path}/qr-image/invalid"), 404, "NOT_FOUND")
    assert_error(client.get(f"/uploads/{item['code']}/{new_image.split('/')[-1]}.png"), 404, "NOT_FOUND")
    assert client.get(new_image).content == changed
    assert len(list(settings.data_dir.glob("uploads/*/*"))) == 1
    client.patch(detail, json={"status": "disabled"}, headers=KEY).raise_for_status()
    disabled = client.get(public_path).json()
    assert disabled["display_state"] == "disabled"
    assert disabled["qr_image_url"] is None and disabled["qr_updated_at"] is None
    validate_schema(disabled, "PublicContainer")
    assert_error(client.get(new_image), 404, "NOT_FOUND")
    assert client.get(updated["current_qr_image_url"], headers=KEY).content == changed
    with TestClient(create_app(settings)) as restarted:
        enabled = restarted.patch(detail, json={"status": "active"}, headers=KEY).json()
        assert enabled["public_url"] == item["public_url"]
        assert enabled["qr_updated_at"] == updated["qr_updated_at"]
        assert restarted.get(new_image).content == changed
        assert restarted.delete(detail, headers=KEY).status_code == 204
        assert_error(restarted.get(new_image), 404, "NOT_FOUND")
        assert not list(settings.data_dir.glob("uploads/*/*"))


@pytest.mark.parametrize(("format", "media_type"), [("JPEG", "image/jpeg"), ("WEBP", "image/webp")])
def test_supported_formats(client, format, media_type):
    item = make_container(client)
    image = BytesIO()
    Image.new("RGB", (16, 24), "white").save(image, format)
    original = image.getvalue()
    data = upload(client, item["id"], original, "fake.png").json()
    response = client.get(data["current_qr_image_url"], headers=KEY)
    assert response.headers["Content-Type"] == media_type
    assert response.content == original


def test_invalid_upload_preserves_image(client):
    item = make_container(client)
    id = item["id"]
    original = qr_bytes()
    upload(client, id, original).raise_for_status()
    large_dimensions = BytesIO()
    Image.new("RGB", (4097, 1)).save(large_dimensions, "PNG")
    for data, status, code in (
        (b"", 422, "INVALID_IMAGE"), (b"<svg/>", 415, "UNSUPPORTED_MEDIA_TYPE"),
        (original[:40], 422, "INVALID_IMAGE"), (large_dimensions.getvalue(), 422, "IMAGE_DIMENSIONS_EXCEEDED"),
        (original.ljust(5242881, b"0"), 413, "IMAGE_TOO_LARGE"),
    ):
        assert_error(upload(client, id, data), status, code)
    path = f"{ADMIN}/{id}/qr-image"
    assert_error(client.put(path, headers=KEY, json={"file": "x"}), 415, "UNSUPPORTED_MEDIA_TYPE")
    part = ("file", ("group.png", original))
    assert_error(client.put(path, headers=KEY, files=[part, part]), 422, "VALIDATION_ERROR")
    assert_error(client.put(path, headers=KEY, files={"other": ("group.png", original)}), 422, "VALIDATION_ERROR")
    assert client.get(path, headers=KEY).content == original


@pytest.mark.parametrize("failure", ["write", "commit"])
def test_storage_failure_preserves_image(client, settings, monkeypatch, failure):
    item = make_container(client)
    original = qr_bytes()
    saved = upload(client, item["id"], original).json()
    opened = Path.open

    def fail_write(path, mode="r", *args, **kwargs):
        if mode == "xb":
            raise OSError("simulated failure")
        return opened(path, mode, *args, **kwargs)

    def fail_commit(session):
        raise SQLAlchemyError("simulated failure")

    with monkeypatch.context() as injected:
        if failure == "write":
            injected.setattr(Path, "open", fail_write)
        else:
            injected.setattr(Session, "commit", fail_commit)
        assert_error(upload(client, item["id"], qr_bytes("replacement")), 500, "STORAGE_ERROR")
    assert client.get(saved["current_qr_image_url"], headers=KEY).content == original
    assert client.get(f"{ADMIN}/{item['id']}", headers=KEY).json() == saved
    assert len(list(settings.data_dir.glob("uploads/*/*"))) == 1


def test_concurrent_replacements(client, settings):
    item = make_container(client)
    images = [qr_bytes("first"), qr_bytes("second")]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda image: upload(client, item["id"], image), images))
    assert [response.status_code for response in results] == [200, 200]
    shown = client.get(f"{PUBLIC}/{item['code']}").json()
    response = client.get(shown["qr_image_url"])
    assert response.status_code == 200 and response.content in images
    paths = list(settings.data_dir.glob("uploads/*/*"))
    assert len(paths) == 1 and paths[0].read_bytes() == response.content
    paths[0].unlink()
    assert_error(client.get(shown["qr_image_url"]), 500, "STORAGE_ERROR")
