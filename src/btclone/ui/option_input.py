"""Plain native fields; optional details hold help and explicit saved-value removal."""

from collections.abc import Callable

import win32con
import win32gui
import wx

from btclone.domain.models import OperationError
from btclone.domain.remotes import Option, parse_rclone_boolean
from btclone.infrastructure.remote_metadata_text import RemoteMetadataText
from btclone.ui.remote_text import option_label


def _boolean_state(value: str) -> bool | None:
    """Keep missing or unrecognized values distinct from an explicit false."""
    try:
        return parse_rclone_boolean(value)
    except OperationError:
        return None


class OptionInput:
    """Preserve omitted/redacted values; only deliberate replacements are submitted."""

    def __init__(
        self,
        parent: wx.Window,
        layout: wx.BoxSizer,
        option: Option,
        _: Callable[[str], str],
        value: str = "",
        *,
        metadata: RemoteMetadataText | None = None,
        editing: bool = False,
        present: bool = False,
        saved_password: str | None = None,
    ) -> None:
        self.option, self.editing, self.present, self._ = option, editing, present, _
        self.remove_saved = False
        self.on_change: Callable[[], None] | None = None
        self.metadata = metadata or RemoteMetadataText("")
        self.caption = option_label(option, self.metadata, _)
        self.choices = [v for v, _help in option.examples]
        self.numeric_off = (
            not option.secret
            and option.kind in {"SizeSuffix", "Duration"}
            and "off" in (value, option.default, *self.choices)
        )
        checkbox = option.kind == "bool" and not option.secret
        self.suggestions = self.add_suggestions(
            parent, layout, exclusive=option.exclusive or checkbox
        )
        caption = self.input_label()
        if not checkbox:
            label = wx.StaticText(parent, label=caption)
            label.Wrap(parent.FromDIP(560))
            layout.Add(label, 0, wx.TOP | wx.LEFT | wx.RIGHT, 8)
        boolean_value = _boolean_state(value) if checkbox else None
        if option.secret:
            self.control = wx.TextCtrl(
                parent,
                style=wx.TE_PASSWORD,
            )
            # Two extra UTF-16 units ensure oversized native insertions remain
            # invalid after truncation instead of becoming an accepted secret.
            self.control.SetMaxLength(131074)
            if editing and option.password and saved_password:
                self.control.ChangeValue(saved_password)
            # Keep the native protected edit role and standard editing/undo.
            # Only the masking glyph changes; no placeholder is ever submitted.
            win32gui.SendMessage(
                self.control.GetHandle(), win32con.EM_SETPASSWORDCHAR, ord("*"), 0
            )
        elif checkbox:
            self.control = wx.CheckBox(parent, label=caption)
            self.control.SetValue(
                _boolean_state(option.default) is True
                if boolean_value is None
                else boolean_value
            )
        elif option.exclusive:
            self.control = self.make_choice(parent, value)
        else:
            self.control = wx.TextCtrl(parent, value=self.display_value(value))
        if self.suggestions is not None:
            self.control.Bind(wx.EVT_TEXT, self.update_suggestion)
            self.update_suggestion()
        self.initial = self._selected_value()
        controls = wx.BoxSizer(wx.HORIZONTAL)
        controls.Add(
            self.control, 1, wx.ALIGN_CENTER_VERTICAL if checkbox else wx.EXPAND
        )
        if not checkbox:
            self.control.SetMinSize(parent.FromDIP((220, -1)))
        self.details = wx.Button(parent, label=_("Details..."))
        self.details.SetName(_("Details for %(field)s") % {"field": self.caption})
        self.details.Bind(wx.EVT_BUTTON, self.show_details)
        controls.Add(self.details, 0, wx.LEFT, 8)
        layout.Add(controls, 0, wx.EXPAND | wx.ALL, 8)
        self.notice = wx.StaticText(parent)
        self.kept_notice = (
            _("A saved value is kept unless you enter a replacement.")
            if editing
            and present
            and (
                option.secret
                or not self.initial
                or (checkbox and boolean_value is None)
            )
            else ""
        )
        if editing and option.password:
            if not present or saved_password == "":
                self.kept_notice = _("No password is saved.")
            elif saved_password is None:
                self.kept_notice = (
                    _(
                        "The saved password could not be loaded. Leave the field unchanged to keep it."
                    )
                    + "\n"
                    + self.kept_notice
                )
        self.notice.SetLabel(self.kept_notice)
        self.notice.Show(bool(self.kept_notice))
        self.notice.Wrap(parent.FromDIP(560))
        layout.Add(self.notice, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
        if option.name in {"key_file", "known_hosts_file", "pubkey_file"}:
            browse = wx.Button(parent, label=_("Choose file..."))

            def choose(event: wx.Event) -> None:
                dialog = wx.FileDialog(
                    parent,
                    _("Choose an existing key or known hosts file"),
                    style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
                )
                try:
                    if dialog.ShowModal() == wx.ID_OK:
                        self.set_removed(False)
                        self.set_value(dialog.GetPath())
                finally:
                    dialog.Destroy()
                    self.control.SetFocus()

            browse.Bind(wx.EVT_BUTTON, choose)
            layout.Add(browse, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

    def input_label(self) -> str:
        _ = self._
        caption = self.caption
        if self.numeric_off:
            caption = _("%(field)s (-1 uses rclone's off value)") % {"field": caption}
        if self.option.required:
            caption = _("%(field)s (required)") % {"field": caption}
        return caption

    def make_choice(self, parent: wx.Window, value: str) -> wx.Choice:
        if "" not in self.choices:
            self.choices.insert(0, "")
        control = wx.Choice(
            parent, choices=[self.choice_label(v) for v in self.choices]
        )
        control.SetSelection(self.choices.index(value) if value in self.choices else 0)
        return control

    def add_suggestions(
        self, parent: wx.Window, layout: wx.BoxSizer, *, exclusive: bool
    ) -> wx.Choice | None:
        if not self.choices or self.option.secret or exclusive:
            return None
        _ = self._
        if "" not in self.choices:
            self.choices.insert(0, "")
        presets = wx.BoxSizer(wx.HORIZONTAL)
        label = wx.StaticText(
            parent, label=_("Suggested values for %(field)s") % {"field": self.caption}
        )
        label.Wrap(parent.FromDIP(260))
        presets.Add(label, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        suggestions = wx.Choice(
            parent, choices=[self.choice_label(choice) for choice in self.choices]
        )
        suggestions.SetMinSize(parent.FromDIP((220, -1)))
        suggestions.Bind(wx.EVT_CHOICE, self.choose_suggestion)
        presets.Add(suggestions, 1, wx.EXPAND)
        layout.Add(presets, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 8)
        return suggestions

    def show_details(self, event: wx.Event) -> None:
        _ = self._
        dialog = wx.Dialog(
            self.control.GetParent(),
            title=self.caption,
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        layout = wx.BoxSizer(wx.VERTICAL)
        layout.Add(wx.StaticText(dialog, label=_("Field help")), 0, wx.ALL, 12)
        help_control = wx.TextCtrl(
            dialog, value=self.help_text(), style=wx.TE_MULTILINE | wx.TE_READONLY
        )
        layout.Add(help_control, 1, wx.EXPAND | wx.ALL, 12)
        reset = wx.CheckBox(dialog, label=_("Remove saved value and use the default"))
        reset.SetValue(self.remove_saved)
        reset.Show(self.editing and self.present)
        layout.Add(reset, 0, wx.ALL, 12)
        layout.Add(
            dialog.CreateButtonSizer(wx.OK | wx.CANCEL), 0, wx.EXPAND | wx.ALL, 12
        )
        dialog.SetSizer(layout)
        dialog.SetSize(dialog.FromDIP((600, 380)))
        dialog.SetMinSize(dialog.FromDIP((480, 300)))
        help_control.SetFocus()
        try:
            if dialog.ShowModal() == wx.ID_OK:
                self.set_removed(reset.GetValue())
        finally:
            dialog.Destroy()
            (self.details if self.remove_saved else self.control).SetFocus()

    def help_text(self) -> str:
        _ = self._
        option = self.option
        translated = self.metadata.help(option)
        sections = [translated] if translated != option.help else []
        original = [option.help] if option.help else []
        if not option.secret:
            for value, source in option.examples:
                help_text = self.metadata.example_help(option, value, source)
                if help_text != source:
                    sections.append(f"{self.choice_label(value)}: {help_text}")
                original.append(f"{value}: {source}" if source else value)
        if original:
            sections.append(
                _("Original upstream help (English)") + "\n" + "\n\n".join(original)
            )
        sections.append(
            _("Default: %(value)s")
            % {
                "value": _("Secret; hidden")
                if option.secret
                else self.display_value(option.default)
            }
        )
        return "\n\n".join(sections)

    def display_value(self, value: str) -> str:
        if self.numeric_off:
            if value == "off":
                return "-1"
            # A bare -1 is a valid negative duration in an existing config.
            if self.option.kind == "Duration" and value == "-1":
                return "-1s"
        return value

    def choose_suggestion(self, event: wx.CommandEvent) -> None:
        """Copy the selected rclone value into the editable field."""
        self.set_value(self.choices[event.GetSelection()])

    def update_suggestion(self, event: wx.CommandEvent | None = None) -> None:
        """Show a selected preset only while its value matches the text."""
        if self.suggestions is not None:
            value = self.display_value(self.value())
            self.suggestions.SetSelection(
                next(
                    (
                        i
                        for i, choice in enumerate(self.choices)
                        if self.display_value(choice) == value
                    ),
                    wx.NOT_FOUND,
                )
            )
        if event is not None:
            event.Skip()

    def choice_label(self, value: str) -> str:
        if not value:
            default = self.option.default
            label = self.choice_label(default) if default else self._("empty")
            return self._("Use default (%(value)s)") % {"value": label}
        display = self.display_value(value)
        return (
            display
            if display != value
            else self.metadata.example_label(self.option, value)
        )

    def set_value(self, value: str) -> None:
        """Set the native control from an rclone value."""
        if isinstance(self.control, wx.CheckBox):
            self.control.SetValue(parse_rclone_boolean(value))
        elif isinstance(self.control, wx.Choice):
            if value not in self.choices:
                self.choices.append(value)
                self.control.Append(self.choice_label(value))
            self.control.SetSelection(self.choices.index(value))
        else:
            self.control.SetValue(self.display_value(value))

    def set_removed(self, removed: bool) -> None:
        """Keep the pending removal visible and allow its explicit reversal."""
        self.remove_saved = removed
        self.control.Enable(not removed)
        if self.suggestions is not None:
            self.suggestions.Enable(not removed)
        self.notice.SetLabel(
            self._("Saved value will be removed.") if removed else self.kept_notice
        )
        self.notice.Show(removed or bool(self.kept_notice))
        self.notice.Wrap(self.control.GetParent().FromDIP(560))
        window = self.control.GetParent()
        while window:
            window.Layout()
            if isinstance(window, wx.ScrolledWindow):
                window.FitInside()
            window = window.GetParent()
        if self.on_change:
            self.on_change()

    def _selected_value(self) -> str | None:
        if isinstance(self.control, wx.CheckBox):
            return "true" if self.control.GetValue() else "false"
        if isinstance(self.control, wx.Choice):
            index = self.control.GetSelection()
            return self.choices[index] if index >= 0 else None
        value = self.control.GetValue()
        return "off" if self.numeric_off and value == "-1" else value

    def value(self) -> str:
        return self._selected_value() or ""

    @property
    def blank_uses_default(self) -> bool:
        """A blank choice or suggestions field represents the provider default."""
        return isinstance(self.control, wx.Choice) or self.suggestions is not None

    def change(self) -> tuple[str, str | None]:
        """Compare actual protected values; never replace a password with a mask."""
        if self.remove_saved:
            return "remove", None
        value = self._selected_value()
        if (
            self.editing
            and self.present
            and self.option.password
            and self.initial
            and not value
        ):
            return "remove", None
        if value is None or value == self.initial or (self.option.secret and not value):
            return "keep", None
        if not value and self.blank_uses_default:
            return ("remove", None) if self.editing and self.present else ("keep", None)
        if not value and self.editing and self.present and not self.option.required:
            return "remove", None
        return "set", self.option.validate(value)

    def clear(self) -> None:
        if isinstance(self.control, wx.TextCtrl):
            self.control.ChangeValue("")
        self.initial = ""
