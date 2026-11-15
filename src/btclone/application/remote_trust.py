"""Review and persist an explicit SSH host key using the live configuration."""

import csv
import time

from btclone.application.remote_operations import verified_operation
from btclone.application.remote_safety import secure_options
from btclone.application.remotes import RemoteService
from btclone.domain.models import Issue, OperationError
from btclone.domain.remote_graph import RemoteGraph
from btclone.domain.remotes import Remote, RemoteResult
from btclone.domain.ssh_trust import HostKeyOffer, fingerprint
from btclone.infrastructure.ssh_host_key import retrieve


@verified_operation
def inspect_host_key(service: RemoteService, remote: Remote) -> HostKeyOffer:
    """Resolve a verified wrapper lineage and retrieve its SFTP host's public key."""
    binding, definitions, remotes = service.snapshot()
    service.selected(remote, binding)
    registry = service.registry(binding)
    providers = {p.name: p for p in registry}
    lineage = RemoteGraph.build(definitions, registry).lineage(remote.name)
    for name in lineage:
        secure_options(providers[definitions[name]["type"]], definitions[name])
    name = lineage[-1]
    fields = definitions[name]
    if fields.get("type") != "sftp":
        raise OperationError(Issue.REMOTE_UNSUPPORTED)
    # Never inspect a different route by silently bypassing a configured proxy.
    # Proxy credentials must not be passed to the public-only probe helper.
    if any(fields.get(key) for key in ("socks_proxy", "http_proxy")):
        raise OperationError(Issue.REMOTE_UNSUPPORTED)
    provider = providers["sftp"]
    if not {"host_keys", "known_hosts_file", "pin_host_key"} <= {
        o.name for o in provider.options
    }:
        raise OperationError(Issue.REMOTE_UNSUPPORTED)
    host = fields.get("host", provider.option("host").default)
    try:
        port = int(fields.get("port") or provider.option("port").default or "22")
    except ValueError as exc:
        raise OperationError(Issue.REMOTE_INPUT) from exc
    if (
        not host
        or len(host) > 253
        or any(c.isspace() or ord(c) < 32 or c in "/\\$%" for c in host)
        or not 1 <= port <= 65535
    ):
        raise OperationError(Issue.REMOTE_INPUT)
    public_key = retrieve(host, port, service.service.cancel)
    after, _, _ = service.snapshot()
    if after.config_id != binding.config_id:
        raise OperationError(Issue.CONFIG_CONFLICT)
    previous: tuple[str, ...] = ()
    try:
        entries = next(csv.reader([fields.get("host_keys", "")], strict=True))
        previous = tuple(
            fingerprint(entry.strip()) for entry in entries if entry.strip()
        )
    except OperationError, csv.Error:
        # Invalid old pins must not block recovery or enter a dialog as raw text.
        pass
    return HostKeyOffer(
        next(r for r in remotes if r.name == name),
        host,
        port,
        public_key,
        previous,
        fields.get("known_hosts_file", ""),
        time.monotonic() + 600,
    )


@verified_operation
def trust_host_key(service: RemoteService, offer: HostKeyOffer) -> RemoteResult:
    """Persist exactly the reviewed key, rejecting stale or expired approval.

    Switch this remote to explicit pinning; never edit a shared known_hosts file
    or leave automatic first-use acceptance enabled. Validate the selected
    remote and endpoint again before sending the key to rclone.
    """
    if time.monotonic() > offer.expires_at:
        raise OperationError(Issue.REMOTE_STALE)
    fingerprint(offer.public_key)
    binding, definitions, _ = service.snapshot()
    service.selected(offer.remote, binding)
    fields = definitions[offer.remote.name]
    if fields.get("type") != "sftp":
        raise OperationError(Issue.REMOTE_STALE)
    provider = service.provider(binding, "sftp")
    host = fields.get("host", provider.option("host").default)
    try:
        port = int(fields.get("port") or provider.option("port").default or "22")
    except ValueError as exc:
        raise OperationError(Issue.REMOTE_INPUT) from exc
    if (host, port) != (offer.host, offer.port) or any(
        fields.get(key) for key in ("socks_proxy", "http_proxy")
    ):
        raise OperationError(Issue.REMOTE_STALE)
    return service.begin(
        offer.remote.name,
        "sftp",
        {"host_keys": offer.public_key},
        offer.remote,
        removed=("known_hosts_file", "pin_host_key"),
    )
