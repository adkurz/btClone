"""Native typed option inputs; blank or masked secrets are never implicit updates."""

from collections.abc import Callable

import wx

from rclone_manager.domain.models import OperationError
from rclone_manager.domain.remotes import Option, RemoteEditor, remote_name
from rclone_manager.ui.dialogs import show_details
from rclone_manager.ui.remote_text import option_label, security_help


class OptionInput:
    def __init__(
        self,
        parent: wx.Window,
        layout: wx.BoxSizer,
        option: Option,
        _: Callable[[str], str],
        value: str = "",
        *,
        editing: bool = False,
    ) -> None:
        self.option = option
        label = option_label(option, _)
        action_label = wx.StaticText(
            parent, label=_("Action for %(field)s") % {"field": label}
        )
        action_label.Wrap(parent.FromDIP(590))
        layout.Add(
            action_label,
            0,
            wx.TOP | wx.LEFT | wx.RIGHT,
            8,
        )
        self.action = wx.Choice(
            parent,
            choices=[
                _("Keep existing / use default"),
                _("Set value"),
                _("Remove stored option"),
            ],
        )
        self.action.SetSelection(0 if editing or not option.required else 1)
        layout.Add(self.action, 0, wx.EXPAND | wx.ALL, 8)
        caption = _("%(field)s — %(type)s%(required)s") % {
            "field": label,
            "type": option.kind,
            "required": _(" (required)") if option.required else "",
        }
        value_label = wx.StaticText(parent, label=caption)
        value_label.Wrap(parent.FromDIP(590))
        layout.Add(value_label, 0, wx.LEFT | wx.RIGHT, 8)
        self.choices = [v for v, _ in option.examples]
        if option.kind == "bool":
            self.choices = ["false", "true"]
        if option.secret:
            self.control = wx.TextCtrl(parent, style=wx.TE_PASSWORD)
        elif option.exclusive or option.kind == "bool":
            if "" not in self.choices:
                self.choices.insert(0, "")
            self.control = wx.Choice(parent, choices=self.choices)
            self.control.SetSelection(
                self.choices.index(value) if value in self.choices else 0
            )
        elif self.choices:
            self.control = wx.ComboBox(parent, value=value, choices=self.choices)
        else:
            self.control = wx.TextCtrl(parent, value=value)
        layout.Add(self.control, 0, wx.EXPAND | wx.ALL, 8)
        self.control.SetMinSize(parent.FromDIP((220, -1)))
        if option.name in {"key_file", "known_hosts_file", "pubkey_file"}:
            browse = wx.Button(
                parent, label=_("Choose file for %(key)s...") % {"key": option.name}
            )

            def choose(event: wx.Event) -> None:
                dialog = wx.FileDialog(
                    parent,
                    _("Choose an existing key or known hosts file"),
                    style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
                )
                try:
                    if dialog.ShowModal() == wx.ID_OK:
                        self.control.SetValue(dialog.GetPath())
                        self.action.SetSelection(1)
                        self.control.Enable(True)
                finally:
                    dialog.Destroy()
                    self.control.SetFocus()

            browse.Bind(wx.EVT_BUTTON, choose)
            layout.Add(browse, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
        self.control.Enable(self.action.GetSelection() == 1)
        self.action.Bind(
            wx.EVT_CHOICE,
            lambda event: self.control.Enable(self.action.GetSelection() == 1),
        )
        help_button = wx.Button(
            parent,
            label=_("Original English help for %(key)s...") % {"key": option.name},
        )
        help_button.Bind(
            wx.EVT_BUTTON,
            lambda event: show_details(
                parent,
                _("Original upstream help (English)"),
                option.help
                + "\n\n"
                + _("Default: %(value)s")
                % {"value": _("Secret; hidden") if option.secret else option.default}
                + (
                    "\n"
                    + _("Provider variants: %(value)s") % {"value": option.provider}
                    if option.provider
                    else ""
                )
                + "\n\n"
                + "\n".join(f"{v}: {h}" for v, h in option.examples),
            ),
        )
        layout.Add(help_button, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

    def value(self) -> str:
        if isinstance(self.control, wx.Choice):
            return self.control.GetStringSelection()
        return self.control.GetValue()

    def clear(self) -> None:
        if isinstance(self.control, wx.TextCtrl):
            self.control.ChangeValue("")


class RemoteForm(wx.Dialog):
    def __init__(
        self, parent: wx.Window, editor: RemoteEditor, _: Callable[[str], str]
    ) -> None:
        super().__init__(
            parent,
            title=_("Edit remote") if editor.remote else _("Create remote"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.editor, self._ = editor, _
        self.SetSize(self.FromDIP((760, 700)))
        self.SetMinSize(self.FromDIP((650, 500)))
        layout = wx.BoxSizer(wx.VERTICAL)
        layout.Add(wx.StaticText(self, label=_("&Remote name")), 0, wx.ALL, 10)
        self.name = wx.TextCtrl(self, value=editor.remote.name if editor.remote else "")
        self.name.SetEditable(editor.remote is None)
        layout.Add(self.name, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 10)
        notice = wx.StaticText(
            self,
            label=_(
                "Backend: %(backend)s. Unchanged options and secrets are preserved. Set or remove an option explicitly."
            )
            % {"backend": editor.provider.name},
        )
        notice.Wrap(self.FromDIP(690))
        layout.Add(notice, 0, wx.EXPAND | wx.ALL, 10)
        self.ask_all = wx.CheckBox(
            self, label=_("Use step-by-step rclone questions for every option")
        )
        self.ask_all.Show(editor.remote is None)
        layout.Add(self.ask_all, 0, wx.ALL, 10)
        book = wx.Notebook(self)
        self.inputs: dict[tuple[str, str], OptionInput] = {}
        self.holders: dict[tuple[str, str], wx.Panel] = {}
        self.pages: list[wx.ScrolledWindow] = []
        for advanced, label in (
            (False, _("Basic options")),
            (True, _("Advanced options")),
        ):
            page = wx.ScrolledWindow(book, style=wx.VSCROLL)
            page.SetScrollRate(0, 12)
            self.pages.append(page)
            options = wx.BoxSizer(wx.VERTICAL)
            for field in editor.provider.options:
                if field.advanced != advanced or field.hidden:
                    continue
                current = editor.values.get(field.name, field.default)
                holder = wx.Panel(page)
                row = wx.BoxSizer(wx.VERTICAL)
                control = OptionInput(
                    holder, row, field, _, current, editing=editor.remote is not None
                )
                holder.SetSizer(row)
                options.Add(holder, 0, wx.EXPAND)
                self.inputs[field.name, field.provider] = control
                self.holders[field.name, field.provider] = holder
            page.SetSizer(options)
            book.AddPage(page, label)
        layout.Add(book, 1, wx.EXPAND | wx.ALL, 10)
        layout.Add(
            wx.StaticText(self, label=_("Validation details")),
            0,
            wx.LEFT | wx.RIGHT,
            10,
        )
        self.error = wx.TextCtrl(self, style=wx.TE_MULTILINE | wx.TE_READONLY)
        self.error.SetMinSize(self.FromDIP((-1, 55)))
        layout.Add(self.error, 0, wx.EXPAND | wx.ALL, 10)
        help_button = wx.Button(self, label=_("Security and provider &help..."))
        help_button.Bind(
            wx.EVT_BUTTON,
            lambda event: show_details(self, _("Remote setup help"), security_help(_)),
        )
        layout.Add(help_button, 0, wx.LEFT | wx.RIGHT, 10)
        layout.Add(self.CreateButtonSizer(wx.OK | wx.CANCEL), 0, wx.EXPAND | wx.ALL, 10)
        self.SetSizer(layout)
        if provider_input := self.inputs.get(("provider", "")):
            provider_input.action.Bind(wx.EVT_CHOICE, self.variants)
            provider_input.control.Bind(
                wx.EVT_CHOICE
                if isinstance(provider_input.control, wx.Choice)
                else wx.EVT_TEXT,
                self.variants,
            )
        self.variants()
        self.Bind(wx.EVT_BUTTON, self.validate, id=wx.ID_OK)
        self.name.SetFocus()
        self.parameters: dict[str, str] = {}
        self.removed: tuple[str, ...] = ()

    def variants(self, event: wx.Event | None = None) -> None:
        value = self.editor.values.get(
            "provider", self.editor.provider.option("provider").default
        )
        if (
            input_ := self.inputs.get(("provider", ""))
        ) and input_.action.GetSelection() == 1:
            value = input_.value()
        for key, input_ in self.inputs.items():
            self.holders[key].Show(input_.option.applies_to(value))
            input_.control.Enable(input_.action.GetSelection() == 1)
        for page in self.pages:
            page.Layout()
            page.FitInside()
        self.Layout()

    def validate(self, event: wx.Event) -> None:
        try:
            remote_name(self.name.GetValue())
            values = dict(self.editor.values)
            if (
                input_ := self.inputs.get(("provider", ""))
            ) and input_.action.GetSelection() == 1:
                values["provider"] = input_.value()
            parameters = {}
            removed = []
            for (name, _variant), input_ in self.inputs.items():
                variant_value = values.get(
                    "provider", self.editor.provider.option("provider").default
                )
                if not input_.option.applies_to(variant_value):
                    continue
                action = input_.action.GetSelection()
                if action == 1:
                    value = input_.value()
                    if value or not self.ask_all.GetValue():
                        parameters[name] = input_.option.validate(value)
                elif action == 2:
                    removed.append(name)
            self.parameters, self.removed = parameters, tuple(removed)
            self.EndModal(wx.ID_OK)
        except OperationError:
            self.error.ChangeValue(
                self._(
                    "Review the remote name, required values, choices and numeric ranges. No changes have been saved."
                )
            )
            self.Layout()

    def dispose(self) -> None:
        for input_ in self.inputs.values():
            input_.clear()
        self.parameters.clear()
        self.Destroy()
