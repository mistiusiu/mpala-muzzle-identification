import pytest

from muzzles.models import Attempt, Cow, MuzzlePhoto

from .conftest import photo

pytestmark = pytest.mark.django_db

RED, GREEN, BLACK = (200, 40, 40), (40, 200, 40), (0, 0, 0)


def enrol(client, animal_id, rgb, n=3):
    return client.post("/api/cows/", {"animal_id": animal_id, "photos": [photo(rgb, f"{animal_id}-{i}.jpg") for i in range(n)]})


def test_status_reports_the_threshold(client):
    body = client.get("/api/status/").json()
    assert body["ready"] is True
    assert body["threshold"] == 0.6848


def test_detect_finds_a_muzzle_and_stores_the_crop(client):
    body = client.post("/api/detect/", {"photo": photo(RED)}).json()
    assert body["outcome"] == "detected"
    assert body["box"] and body["crop_url"] and body["raw_crop_data"].startswith("data:image/jpeg")


def test_detect_without_a_muzzle(client):
    body = client.post("/api/detect/", {"photo": photo(BLACK)}).json()
    assert body["outcome"] == "no_muzzle"
    assert body["box"] is None


def test_identify_against_an_empty_database(client):
    assert client.post("/api/identify/", {"photo": photo(RED)}).json()["outcome"] == "empty"


def test_enrol_then_identify_the_same_cow(client):
    r = enrol(client, "L36", RED)
    assert r.status_code == 201
    assert Cow.objects.get(animal_id="L36").photos.count() == 3

    body = client.post("/api/identify/", {"photo": photo(RED), "expected_animal_id": "L36"}).json()
    assert body["outcome"] == "matched"
    assert body["animal_id"] == "L36"
    assert body["correct"] is True


def test_a_cow_not_in_the_database_is_rejected(client):
    enrol(client, "L36", RED)
    body = client.post("/api/identify/", {"photo": photo(GREEN), "expected_animal_id": "L99"}).json()
    assert body["outcome"] == "unknown"
    assert body["animal_id"] is None
    assert body["best_animal_id"] == "L36"
    assert body["correct"] is True  # L99 is not enrolled, so rejecting it is right


def test_enrolling_again_adds_photographs(client):
    enrol(client, "L36", RED, n=2)
    r = enrol(client, "L36", RED, n=1)
    assert r.status_code == 200 and r.json()["created"] is False
    assert MuzzlePhoto.objects.filter(cow__animal_id="L36").count() == 3


def test_enrolling_a_lookalike_warns(client):
    enrol(client, "L36", RED)
    body = enrol(client, "L37", RED).json()
    assert body["lookalike"]["animal_id"] == "L36"


def test_enrolment_with_no_muzzle_creates_nothing(client):
    r = enrol(client, "L36", BLACK)
    assert r.status_code == 422
    assert not Cow.objects.exists()


def test_photographs_without_a_muzzle_are_skipped_at_enrolment(client):
    files = [photo(RED, "a.jpg"), photo(BLACK, "b.jpg")]
    body = client.post("/api/cows/", {"animal_id": "L36", "photos": files}).json()
    assert [r["muzzle_found"] for r in body["results"]] == [True, False]
    assert body["cow"]["photos"] == 1


def test_unreadable_upload(client):
    from django.core.files.uploadedfile import SimpleUploadedFile

    r = client.post("/api/identify/", {"photo": SimpleUploadedFile("x.jpg", b"not a photograph")})
    assert r.status_code == 400


def test_only_live_enrolments_can_be_removed_from_the_demo(client):
    enrol(client, "L36", RED)
    Cow.objects.create(animal_id="008", source=Cow.Source.SEED)
    assert client.delete("/api/cows/008/").status_code == 403
    assert client.delete("/api/cows/L36/").status_code == 204
    assert list(Cow.objects.values_list("animal_id", flat=True)) == ["008"]


def test_every_call_is_logged(client):
    client.post("/api/detect/", {"photo": photo(RED)})
    client.post("/api/identify/", {"photo": photo(RED)})
    assert list(Attempt.objects.order_by("created_at").values_list("kind", flat=True)) == ["detect", "identify"]


def test_csrf_is_enforced(client):
    from django.test import Client

    strict = Client(enforce_csrf_checks=True)
    assert strict.post("/api/detect/", {"photo": photo(RED)}).status_code == 403


def test_sample_library_refuses_paths_outside_it(client, settings, tmp_path):
    root = tmp_path / "samples"
    (root / "L36").mkdir(parents=True)
    (root / "L36" / "a.jpg").write_bytes(photo(RED).read())
    (tmp_path / "secret.jpg").write_bytes(b"x")
    settings.SAMPLES_DIR = root

    listing = client.get("/api/samples/").json()
    assert listing["animals"] == [{"animal_id": "L36", "in_database": False, "photos": ["a.jpg"]}]
    assert client.get("/api/samples/L36/a.jpg?thumb=1")["Content-Type"] == "image/jpeg"
    assert client.get("/api/samples/L36/..%2F..%2Fsecret.jpg").status_code == 404
    assert client.get("/api/samples/..%2F/secret.jpg").status_code == 404
