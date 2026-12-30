import logging
import mimetypes
import uuid
from urllib.parse import urljoin
from concurrent.futures import ThreadPoolExecutor
from typing import List

import requests
from django.conf import settings
from django.core.files.base import ContentFile
from django.contrib.contenttypes.models import ContentType

from core.net import check_public_http_url, public_session
from adventures.services.media_quota import MediaQuotaExceeded, media_storage_room
from adventures.models import ContentImage
from adventures.services.images.metadata import create_content_image

logger = logging.getLogger(__name__)


def _public_import_error_message(exc):
    if isinstance(exc, ValueError):
        return "Invalid image URL"
    if isinstance(exc, requests.exceptions.Timeout):
        return "Download timeout"
    if isinstance(exc, requests.exceptions.RequestException):
        return "Failed to fetch image from the remote server"
    return "Image import failed"


def download_remote_image(image_url: str, max_redirects: int = 3, timeout: int = 10):
    # A Google photo from a search result is an app address; it is fetched with the server's key.
    from adventures.services.places.photos import (
        PhotoError,
        fetch_google_photo,
        google_photo_source_url,
        parse_proxy_photo_url,
    )

    photo = parse_proxy_photo_url(image_url)
    if photo:
        name, reference, size = photo
        try:
            image = fetch_google_photo(name=name, reference=reference, size=size)
        except PhotoError as exc:
            raise ValueError(str(exc)) from None
        return {**image, "source_url": google_photo_source_url(name=name, reference=reference)}

    safe, result = check_public_http_url(image_url)
    if not safe:
        raise ValueError(result)

    headers = {"User-Agent": settings.EXTERNAL_USER_AGENT}
    session = public_session()
    try:
        return _download(session, image_url, headers, max_redirects, timeout)
    finally:
        session.close()


def _download(session, image_url, headers, max_redirects, timeout):
    current_url = image_url
    response = None

    for _ in range(max_redirects + 1):
        response = session.get(
            current_url,
            timeout=timeout,
            headers=headers,
            allow_redirects=False,
        )

        if not response.is_redirect:
            break

        redirect_url = response.headers.get("Location", "")
        if not redirect_url:
            raise ValueError("Redirect with missing Location header")

        redirect_url = urljoin(current_url, redirect_url)
        safe, result = check_public_http_url(redirect_url)
        if not safe:
            raise ValueError(f"Redirect blocked: {result}")

        current_url = redirect_url
    else:
        raise ValueError("Too many redirects")

    if response is None:
        raise ValueError("Failed to fetch image")

    response.raise_for_status()

    content_type = response.headers.get("Content-Type", "").split(";")[0].strip().lower()
    if not content_type.startswith("image/"):
        raise ValueError("URL does not point to an image")

    ext = mimetypes.guess_extension(content_type) or ".jpg"
    if ext == ".jpe":
        ext = ".jpg"

    return {
        "filename": f"remote_{uuid.uuid4().hex}{ext}",
        "content": response.content,
        "content_type": content_type,
        "source_url": image_url,
    }


def _download_in_batches(urls, batch_size, credits):
    """
    Yield ``(url, file_data, error_message)`` in the order of ``urls``, ``batch_size`` at a time, so
    a long list never has every picture in memory at once.
    """

    def fetch(url):
        if url in credits and not credits[url]:
            return url, None, "Photo credit could not be loaded"
        try:
            return url, download_remote_image(url), None
        except Exception as exc:
            logger.warning("Image import failed for URL %s", url, exc_info=True)
            return url, None, _public_import_error_message(exc)

    with ThreadPoolExecutor(max_workers=batch_size) as executor:
        for start in range(0, len(urls), batch_size):
            yield from executor.map(fetch, urls[start:start + batch_size])


def import_remote_images_for_object(
    content_object,
    urls: List[str],
    owner=None,
    max_workers: int = 5,
    explicit_source: str | None = None,
):
    from adventures.services.places.photos import photo_credits

    content_type = ContentType.objects.get_for_model(content_object.__class__)
    object_id = str(content_object.id)
    image_owner = owner or getattr(content_object, "user", None)

    existing_image_count = ContentImage.objects.filter(content_type=content_type, object_id=object_id).count()
    set_primary_next = existing_image_count == 0

    # Looked up here, never taken from the request.
    credits = photo_credits(urls)
    created_images = []
    results = []
    failed = []

    for image_url, file_data, error_message in _download_in_batches(urls, max_workers, credits):
        if error_message:
            failure = {"url": image_url, "error": error_message}
            results.append({**failure, "status": "failed"})
            failed.append(failure)
            continue

        image_file = ContentFile(file_data["content"], name=file_data["filename"])
        try:
            with media_storage_room(image_owner, len(file_data["content"])):
                image = create_content_image(
                    user=image_owner,
                    content_type=content_type,
                    object_id=object_id,
                    image_file=image_file,
                    file_bytes=file_data["content"],
                    # Not `image_url`: an app photo path is relative, and source_url must be absolute.
                    source_url=file_data.get("source_url") or image_url,
                    # Where a photo with a credit comes from is known.
                    explicit_source=None if image_url in credits else explicit_source,
                    credit=credits.get(image_url),
                    is_primary=set_primary_next,
                )
        except MediaQuotaExceeded as exc:
            failure = {"url": image_url, "error": "Media storage limit exceeded", "details": exc.extra}
            results.append({**failure, "status": "failed"})
            failed.append(failure)
            continue
        if set_primary_next:
            set_primary_next = False

        created_images.append(image)
        results.append({"url": image_url, "status": "created", "id": str(image.id)})

    return {
        "created_images": created_images,
        "results": results,
        "created_count": len(created_images),
        "requested_count": len(urls),
        "failed_count": len(failed),
        "failed": failed,
    }
