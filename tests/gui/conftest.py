from __future__ import annotations

import gc

import pytest


@pytest.fixture(autouse=True)
def collect_tk_objects():
    """Free Tk objects in the main thread.

    Python may otherwise free them later in a web server thread of another test. Tk then
    makes that thread wait one second for each object, and requests time out.
    """
    yield
    gc.collect()
