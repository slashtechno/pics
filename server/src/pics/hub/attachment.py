"""Name a download, for a header that can only carry ASCII."""

import re
from urllib.parse import quote


def attachment(name: str) -> dict[str, str]:
    """The Content-Disposition header that saves a response as `name`: the exact name for browsers that read `filename*`,
    and an ASCII stand-in for the rest."""
    stand_in = re.sub(r'[^\x20-\x7e]|["\\%]', "_", name)
    return {"Content-Disposition": f"attachment; filename=\"{stand_in}\"; filename*=UTF-8''{quote(name, safe='')}"}
