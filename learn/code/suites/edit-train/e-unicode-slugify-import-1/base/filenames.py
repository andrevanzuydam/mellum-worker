"""Turn document titles into safe file names."""


def safe_filename(title, ext="txt"):
    return f"{slugify(title) or 'untitled'}.{ext}"
