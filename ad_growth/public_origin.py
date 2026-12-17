"""Strict, side-effect-free origin validation shared by app and release tooling."""
import ipaddress
import re


def validate_public_origin(value: str) -> str:
    message = "APP_PUBLIC_ORIGIN must be an HTTPS origin with only a host and optional port (1-65535)"
    # Full matching rejects controls and URL suffixes before a URL parser can discard them.
    match = re.fullmatch(r"https://(?P<host>\[[0-9a-f:.]+\]|[a-z0-9.-]+)(?::(?P<port>[0-9]+))?", value, re.IGNORECASE | re.ASCII)
    if match is None:
        raise ValueError(message)
    host, port = match.group("host", "port")
    try:
        if host.startswith("["):
            host = f"[{ipaddress.IPv6Address(host[1:-1])}]"
        elif re.fullmatch(r"[0-9.]+", host):
            host = str(ipaddress.IPv4Address(host))
        else:
            if len(host) > 253 or any(
                not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label, re.IGNORECASE | re.ASCII)
                for label in host.rstrip(".").split(".")
            ) or host.endswith(".."):
                raise ValueError(message)
            host = host.lower()
        if port is not None and not 1 <= int(port) <= 65535:
            raise ValueError(message)
    except ValueError:
        raise ValueError(message) from None
    return f"https://{host}" + (f":{int(port)}" if port is not None else "")
