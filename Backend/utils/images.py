"""Avatar images: decide what a file really is from its first bytes (the name and Content-Type are user-controlled)."""

SIGNATURES = (
    (b"\x89PNG\r\n\x1a\n", "png", "image/png"),
    (b"\xff\xd8\xff", "jpg", "image/jpeg"),
)
EXTENSIONS = ("png", "jpg", "webp")
MIME = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}


def sniff_image(data: bytes) -> tuple[str, str] | None:
    """(extension, mime type) for a PNG, JPEG or WebP; None for anything else."""
    for magic, ext, mime in SIGNATURES:
        if data.startswith(magic):
            return ext, mime
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp", "image/webp"
    return None