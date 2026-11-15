"""Native remote assistant with optional advanced settings."""

from collections.abc import Callable

import wx

from btclone.domain.models import OperationError
from btclone.domain.remotes import Option, RemoteEditor, remote_name
from btclone.infrastructure.remote_metadata_text import RemoteMetadataText
from btclone.ui.crypt_target import CryptTarget
from btclone.ui.dialogs import show_details
from btclone.ui.option_input import OptionInput
from btclone.ui.remote_text import security_help


class RemoteForm(wx.Dialog):
    def __init__(
        self,
        parent: wx.Window,
        editor: RemoteEditor,
        _: Callable[[str], str],
        *,
        metadata: RemoteMetadataText | None = None,
    ) -> None:
        super().__init__(
            parent,
            title=_("Edit remote") if editor.remote else _("Add remote"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.editor, self._, self.step = editor, _, 0
        self.first_step = 1 if editor.remote else 0
        self.metadata = metadata or RemoteMetadataText(editor.provider.name)
        self.parameters: dict[str, str] = {}
        self.removed: tuple[str, ...] = ()
        self.invalid_input: OptionInput | None = None
        self.on_submit: Callable[[], None] | None = None
        self.on_prepare: Callable[[], None] | None = None
        self.on_back: Callable[[], None] | None = None
        self.on_continue: Callable[[], None] | None = None
        self.SetSize(self.FromDIP((740, 660)))
        self.SetMinSize(self.FromDIP((650, 500)))
        layout = wx.BoxSizer(wx.VERTICAL)
        self.heading = wx.StaticText(self)
        layout.Add(self.heading, 0, wx.EXPAND | wx.ALL, 12)
        self.pages = [wx.Panel(self), wx.ScrolledWindow(self), wx.Panel(self)]
        self.pages[1].SetScrollRate(0, 12)
        for page in self.pages:
            layout.Add(page, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 12)
        identity = wx.BoxSizer(wx.VERTICAL)
        identity.Add(
            wx.StaticText(self.pages[0], label=_("&Remote name")), 0, wx.ALL, 8
        )
        self.name = wx.TextCtrl(
            self.pages[0], value=editor.remote.name if editor.remote else ""
        )
        self.name.SetEditable(editor.remote is None)
        identity.Add(self.name, 0, wx.EXPAND | wx.ALL, 8)
        notice = wx.StaticText(
            self.pages[0],
            label=_("Choose a name you will recognize. Storage provider: %(provider)s.")
            % {
                "provider": self.metadata.description(editor.provider)
                or editor.provider.name
            },
        )
        notice.Wrap(self.FromDIP(590))
        identity.Add(notice, 0, wx.EXPAND | wx.ALL, 8)
        self.pages[0].SetSizer(identity)
        settings = wx.BoxSizer(wx.VERTICAL)
        if editor.remote:
            context = wx.StaticText(
                self.pages[1],
                label=_("Remote: %(name)s\nStorage provider: %(provider)s")
                % {
                    "name": editor.remote.name,
                    "provider": self.metadata.description(editor.provider)
                    or editor.provider.name,
                },
            )
            context.Wrap(self.FromDIP(500))
            settings.Add(context, 0, wx.EXPAND | wx.ALL, 8)
        notice = wx.StaticText(
            self.pages[1],
            label=_(
                "Enter your remote details. Unchanged settings and saved passwords are kept. Open advanced settings only when needed."
            ),
        )
        notice.Wrap(self.FromDIP(590))
        settings.Add(notice, 0, wx.EXPAND | wx.ALL, 8)
        self.crypt_target = (
            CryptTarget(self.pages[1], editor, _)
            if editor.provider.name == "crypt"
            else None
        )
        if self.crypt_target:
            settings.Add(self.crypt_target, 0, wx.EXPAND)
        # Construct the checkbox and advanced panel after basic controls for tab order.
        self.inputs: dict[tuple[str, str], OptionInput] = {}
        self.holders: dict[tuple[str, str], wx.Panel] = {}
        for field in editor.provider.options:
            if self.crypt_target and field.name == "remote":
                continue
            if not self.is_advanced(field) and not field.hidden:
                self.add_field(self.pages[1], settings, field)
        self.advanced = wx.CheckBox(self.pages[1], label=_("Schow advanced settings"))
        settings.Add(self.advanced, 0, wx.ALL, 8)
        self.advanced_panel = wx.Panel(self.pages[1])
        advanced_layout = wx.BoxSizer(wx.VERTICAL)
        for field in editor.provider.options:
            if self.crypt_target and field.name == "remote":
                continue
            if self.is_advanced(field) and not field.hidden:
                self.add_field(self.advanced_panel, advanced_layout, field)
        self.ask_all = wx.CheckBox(
            self.advanced_panel, label=_("Ask additional provider questions")
        )
        self.ask_all.Show(editor.remote is None)
        advanced_layout.Add(self.ask_all, 0, wx.ALL, 8)
        self.advanced_panel.SetSizer(advanced_layout)
        settings.Add(self.advanced_panel, 0, wx.EXPAND | wx.ALL, 8)
        self.advanced.Bind(wx.EVT_CHECKBOX, self.variants)
        self.pages[1].SetSizer(settings)
        review_layout = wx.BoxSizer(wx.VERTICAL)
        review_layout.Add(
            wx.StaticText(self.pages[2], label=_("Review your remote")),
            0,
            wx.ALL,
            8,
        )
        self.review = wx.TextCtrl(self.pages[2], style=wx.TE_MULTILINE | wx.TE_READONLY)
        review_layout.Add(self.review, 1, wx.EXPAND | wx.ALL, 8)
        self.pages[2].SetSizer(review_layout)
        self.error_label = wx.StaticText(self, label=_("Validation details"))
        layout.Add(self.error_label, 0, wx.LEFT | wx.RIGHT, 12)
        self.error = wx.TextCtrl(self, style=wx.TE_MULTILINE | wx.TE_READONLY)
        self.error.SetMinSize(self.FromDIP((-1, 55)))
        layout.Add(self.error, 0, wx.EXPAND | wx.ALL, 12)
        help_button = wx.Button(self, label=_("Remote &help..."))
        help_button.Bind(
            wx.EVT_BUTTON,
            lambda event: show_details(self, _("Remote setup help"), security_help(_)),
        )
        buttons = wx.BoxSizer(wx.HORIZONTAL)
        buttons.Add(help_button, 0, wx.RIGHT, 8)
        buttons.AddStretchSpacer()
        self.back = wx.Button(self, label=_("&Back"))
        self.next = wx.Button(self, wx.ID_OK, _("&Next"))
        self.cancel = wx.Button(self, wx.ID_CANCEL, _("&Cancel"))
        for button in (self.back, self.next, self.cancel):
            buttons.Add(button, 0, wx.LEFT, 8)
        layout.Add(buttons, 0, wx.EXPAND | wx.ALL, 12)
        self.SetSizer(layout)
        self.back.Bind(wx.EVT_BUTTON, self.previous)
        self.next.Bind(wx.EVT_BUTTON, self.validate)
        if provider_input := self.inputs.get(("provider", "")):
            control = provider_input.control
            if isinstance(control, wx.CheckBox):
                event_type = wx.EVT_CHECKBOX
            elif isinstance(control, wx.Choice):
                event_type = wx.EVT_CHOICE
            else:
                event_type = wx.EVT_TEXT
            control.Bind(event_type, self.variants)
            provider_input.on_change = self.variants
        self.variants()
        self.show_step(self.first_step)

    def add_field(self, parent: wx.Window, layout: wx.BoxSizer, field: Option) -> None:
        holder = wx.Panel(parent)
        row = wx.BoxSizer(wx.VERTICAL)
        current = self.editor.values.get(
            field.name, "" if field.name in self.editor.present else field.default
        )
        input_ = OptionInput(
            holder,
            row,
            field,
            self._,
            current,
            metadata=self.metadata,
            editing=self.editor.remote is not None,
            present=field.name in self.editor.present,
            saved_password=self.editor.passwords.get(field.name),
        )
        holder.SetSizer(row)
        layout.Add(holder, 0, wx.EXPAND)
        self.inputs[field.name, field.provider] = input_
        self.holders[field.name, field.provider] = holder

    @staticmethod
    def is_advanced(field: Option) -> bool:
        """Keep optional authorization overrides available without requiring them.

        These are option keys, not evidence that a backend supports OAuth. Only
        rclone's actual continuation may offer browser authorization.
        """
        return field.advanced or (
            not field.required and field.name in {"client_id", "client_secret", "token"}
        )

    def variant(self) -> str:
        value = self.editor.values.get(
            "provider", self.editor.provider.option("provider").default
        )
        if input_ := self.inputs.get(("provider", "")):
            if input_.remove_saved:
                return input_.option.default
            value = input_.value()
        return value

    def variants(self, event: wx.Event | None = None) -> None:
        for key, input_ in self.inputs.items():
            self.holders[key].Show(input_.option.applies_to(self.variant()))
            input_.control.Enable(not input_.remove_saved)
        self.advanced_panel.Show(self.advanced.GetValue())
        self.advanced_panel.Layout()
        self.pages[1].Layout()
        self.pages[1].FitInside()
        self.Layout()
        if event is not None:
            event.Skip()

    def show_step(self, step: int) -> None:
        self.step = step
        titles = [
            self._("Name"),
            self._("Remote settings"),
            self._("Review and save"),
        ]
        self.heading.SetLabel(
            self._("Step %(number)s of %(total)s: %(title)s")
            % {
                "number": step + 1 - self.first_step,
                "total": 3 - self.first_step,
                "title": titles[step],
            }
        )
        for index, page in enumerate(self.pages):
            page.Show(index == step)
        self.error.ChangeValue("")
        self.error.Hide()
        self.error_label.Hide()
        self.back.Enable(step > self.first_step)
        self.next.SetLabel(self._("&Save remote") if step == 2 else self._("&Next"))
        self.next.SetDefault()
        self.Layout()
        if step == 0:
            self.name.SetFocus()
        elif step == 1:
            if self.crypt_target:
                self.crypt_target.remote.SetFocus()
                return
            first = next(
                (
                    input_.suggestions or input_.control
                    for key, input_ in self.inputs.items()
                    if self.holders[key].IsShown()
                    and self.holders[key].GetParent().IsShown()
                    and input_.control.IsEnabled()
                ),
                # Providers with only hidden/advanced options still have a
                # settings page: focus its native checkbox so the page change
                # is apparent to keyboard and screen-reader users.
                self.advanced,
            )
            first.SetFocus()
        else:
            self.review.SetFocus()

    def collect(self) -> None:
        parameters: dict[str, str] = {}
        removed = []
        if self.crypt_target:
            value = self.crypt_target.value()
            if value != self.crypt_target.initial:
                parameters["remote"] = value
        for (name, _variant), input_ in self.inputs.items():
            field = input_.option
            if not field.applies_to(self.variant()):
                continue
            self.invalid_input = input_
            if self.editor.remote is None and self.ask_all.GetValue():
                # Rclone uses parameters as native answer overrides during its
                # entire question loop. Include accepted defaults on creation
                # so unchanged fields are not asked again. Blank private or
                # required inputs remain open for the provider to request.
                value = input_.value()
                if not value and input_.blank_uses_default:
                    value = field.default
                if value or not (field.required or field.secret):
                    parameters[name] = field.validate(value)
                continue
            if (
                self.ask_all.GetValue()
                and not input_.value()
                and not input_.remove_saved
            ):
                continue
            action, value = input_.change()
            if action == "set":
                parameters[name] = value or ""
            elif action == "remove":
                if field.required:
                    field.validate(field.default)
                removed.append(name)
            elif (
                field.required
                and name not in self.editor.present
                and not self.ask_all.GetValue()
            ):
                field.validate(input_.value() or field.default)
        self.parameters, self.removed = parameters, tuple(removed)
        self.invalid_input = None

    def validate(self, event: wx.Event) -> None:
        if self.step == 3 and self.on_continue:
            self.on_continue()
            return
        if self.step == 2 and self.on_submit:
            self.on_submit()
            return
        try:
            self.invalid_input = None
            remote_name(self.name.GetValue())
            if self.step == 0:
                self.show_step(1)
                return
            self.collect()
            if self.step == 1:
                labels = [
                    input_.caption
                    for (name, _variant), input_ in self.inputs.items()
                    if name in self.parameters
                    and input_.option.applies_to(self.variant())
                ]
                text = self._("Remote: %(name)s\nStorage provider: %(provider)s") % {
                    "name": self.name.GetValue(),
                    "provider": self.editor.provider.name,
                }
                text += "\n\n" + self._("Changed fields: %(fields)s") % {
                    "fields": ", ".join(labels)
                    or self._("None; existing values or defaults are kept"),
                }
                text += "\n" + self._("Removed saved fields: %(fields)s") % {
                    "fields": ", ".join(self.removed) or self._("None"),
                }
                if self.ask_all.GetValue():
                    text += "\n" + self._(
                        "Additional provider questions are completed here before the remote is saved."
                    )
                text += "\n\n" + self._(
                    "Values and passwords are hidden in this summary. Saving keeps a backup; cloud files are not changed."
                )
                self.review.ChangeValue(text)
                if self.on_prepare:
                    self.on_prepare()
                else:
                    self.show_step(2)
            else:
                if self.on_submit:
                    self.on_submit()
                else:
                    self.EndModal(wx.ID_OK)
        except OperationError:
            message = self._(
                "Review the remote name and required fields, choices or numeric ranges. No changes have been saved."
            )
            if self.invalid_input:
                message = self.invalid_input.caption + "\n" + message
                if self.is_advanced(self.invalid_input.option):
                    self.advanced.SetValue(True)
                    self.variants()
            self.error.ChangeValue(message)
            self.error_label.Show()
            self.error.Show()
            self.Layout()
            self.error.SetFocus()

    def previous(self, event: wx.Event) -> None:
        if self.step == 2 and self.on_back:
            self.on_back()
        elif self.step > self.first_step:
            self.show_step(self.step - 1)

    def dispose(self) -> None:
        for input_ in self.inputs.values():
            input_.clear()
        self.editor.passwords.clear()
        self.parameters.clear()
        self.Destroy()
