"""One way to name a movement in every output (screen, reports, CSV/JSON notes).

Every detected movement gets a *movement number* (``attempt_id``: 1, 2, 3 ...
in time order, including movements that were not counted). Only complete
movements also get a *rep number*. Data files always carry both fields; text
shown to people uses the rep number and adds the movement number only when
the two differ, so the two numbering systems can never be confused:

    rep 10                       (rep number == movement number)
    rep 10 (movement 11)         (an uncounted movement happened earlier)
    movement 9 (not counted)
"""

from __future__ import annotations

from typing import Optional


def movement_ref(number: Optional[int], attempt_id: Optional[int], lang: str = "en") -> str:
    if attempt_id is None and number is None:
        return "—"
    if lang == "tr":
        if number is None:
            return f"{attempt_id}. hareket (sayılmayan)"
        if attempt_id is None or attempt_id == number:
            return f"{number}. tekrar"
        return f"{number}. tekrar ({attempt_id}. hareket)"
    if number is None:
        return f"movement {attempt_id} (not counted)"
    if attempt_id is None or attempt_id == number:
        return f"rep {number}"
    return f"rep {number} (movement {attempt_id})"
