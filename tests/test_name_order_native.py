"""Native lists sort names while keeping actions attached to the selected entry."""

from dataclasses import replace
from functools import partial
from uuid import uuid4

import pytest
from test_native import app as app

from btclone.domain.models import Language
from btclone.domain.mounts import MountProfile
from btclone.domain.remotes import Remote
from btclone.domain.transfers import Endpoint, TransferProfile
from btclone.infrastructure.localization import Translation
from btclone.ui.frame import MainFrame


@pytest.mark.native
def test_native_name_order_preserves_selection_after_rename(app):
    language = Language.ENGLISH
    frame = MainFrame(Translation(language), language)
    config_id, remote_id, profile_id = (str(uuid4()) for _ in range(3))
    remote = Remote(config_id, remote_id, "0" * 64, "beta", "local")
    mount = MountProfile(profile_id, config_id, remote_id, "beta")
    transfer = TransferProfile(
        profile_id,
        config_id,
        "beta",
        Endpoint("source", remote_id),
        Endpoint("destination", remote_id),
    )
    views = (
        (frame.remotes, frame.remotes.render, remote, "remote_id"),
        (
            frame.mounts,
            partial(frame.mounts.render, observations=(), names={remote_id: "disk"}),
            mount,
            "profile_id",
        ),
        (
            frame.transfers,
            partial(frame.transfers.render, latest=()),
            transfer,
            "profile_id",
        ),
    )
    frame.Show()
    try:
        for view, render, selected, identity in views:
            frame.notebook.SetSelection(frame.notebook.FindPage(view))
            other_rows = tuple(
                replace(selected, name=name, **{identity: str(uuid4())})
                for name in ("Zebra", "Äpfel", "alpha", "Alpha")
            )
            render((selected, *other_rows))
            table = view.table
            assert tuple(table.GetItemText(i) for i in range(table.GetItemCount())) == (
                "Alpha",
                "alpha",
                "Äpfel",
                "beta",
                "Zebra",
            )
            table.Select(3)
            table.Focus(3)
            assert view.selected() == selected

            renamed = replace(selected, name="Adler")
            render((*reversed(other_rows), renamed))
            assert table.GetItemText(0) == "Adler"
            assert table.GetFirstSelected() == table.GetFocusedItem() == 0
            assert view.selected() == renamed

            render(other_rows)
            assert view.selected() is None
    finally:
        frame.Destroy()
        app.Yield()
