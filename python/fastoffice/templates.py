from pathlib import Path

from ._native import Source


class Rendered:
    def __init__(self, source, values):
        self.source = source
        self.values = {key: str(v) for key, v in values.items()}

    def save(self, path, compression=6):
        self.source.save(Path(path), self.values, compression)


class Template:
    @classmethod
    def open(cls, path, max_bytes=256 * 1024 * 1024):
        obj = cls()
        obj.source = Source(Path(path), max_bytes)
        return obj

    def render(self, values):
        return Rendered(self.source, values)

    def render_many(self, records, output_dir, filename, *, workers=1, compression=6):
        """Render independent filenames. Parallel mode bounds work in flight."""
        if type(workers) is not int or not 1 <= workers <= 32:
            raise ValueError("workers must be an integer from 1 to 32")
        if type(compression) is not int or not 0 <= compression <= 9:
            raise ValueError("compression must be 0..9")
        root = Path(output_dir)
        root.mkdir(parents=True, exist_ok=True)

        def job(row):
            name = filename.format_map(row)
            if not name or name in (".", "..") or any(c in name for c in "/\\:\0"):
                raise ValueError("expected a simple output filename")
            return self.render(row), root / name

        if workers == 1:
            for row in records:
                rendered, path = job(row)
                rendered.save(path, compression)
            return

        from collections import deque
        from concurrent.futures import ThreadPoolExecutor

        # Snapshot mutable input on the caller thread. A generator can reuse
        # the same dict. Never enqueue the entire input or retain all futures.
        pending = deque()
        active = set()

        def finish():
            path, future = pending.popleft()
            future.result()
            active.remove(path)

        with ThreadPoolExecutor(max_workers=workers) as pool:
            try:
                for row in records:
                    rendered, path = job(row)
                    while len(pending) >= 2 * workers or path in active:
                        finish()
                    pending.append(
                        (path, pool.submit(rendered.save, path, compression))
                    )
                    active.add(path)
                while pending:
                    finish()
            finally:
                for _, future in pending:
                    future.cancel()
