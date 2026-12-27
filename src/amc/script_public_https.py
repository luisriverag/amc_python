"""Direct HTTPS for web previews. A script cannot choose a proxy or DNS alias."""

from __future__ import annotations

import ipaddress
import socket
import ssl
from http.client import HTTPSConnection
from urllib.request import HTTPSHandler


def public_address(host: str) -> tuple[int, str]:
    """Resolve once and reject ambiguous public/private or scoped answers."""
    addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    if not addresses:
        raise OSError("No address")
    for family, _, _, _, target in addresses:
        ip = ipaddress.ip_address(target[0])
        if (
            family not in (socket.AF_INET, socket.AF_INET6)
            or not ip.is_global
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_loopback
            or ip.is_link_local
            or (
                isinstance(ip, ipaddress.IPv6Address)
                and (
                    ip.ipv4_mapped is not None
                    or ip.sixtofour is not None
                    or ip.teredo is not None
                    or ip.scope_id
                    or len(target) != 4
                    or target[3]
                    or ip not in ipaddress.ip_network("2000::/3")
                )
            )
        ):
            raise OSError("The script host must resolve only to public addresses.")
    return addresses[0][0], str(addresses[0][4][0])


class PublicConnection(HTTPSConnection):
    def connect(self) -> None:
        family, address = public_address(self.host)
        # Connect the checked numeric address. TLS verifies the original DNS name.
        with socket.socket(family, socket.SOCK_STREAM) as raw:
            raw.settimeout(self.timeout)
            raw.connect((address, 443))
            self.sock = ssl.create_default_context().wrap_socket(raw, server_hostname=self.host)


class PublicHTTPS(HTTPSHandler):
    def https_open(self, request):
        return self.do_open(PublicConnection, request)
