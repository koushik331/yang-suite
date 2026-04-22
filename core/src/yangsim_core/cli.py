"""yangsim-core command-line entry point."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import click

from .loader import load_module
from .netconf_server import NetconfServer
from .probe import probe
from .state_gen import StateGenerator


@click.group()
@click.version_option()
def main() -> None:
    """yangsim-core — YANG-backed synthetic NETCONF device."""


@main.command()
@click.option("--module", "module_path", required=True, type=click.Path(exists=True, dir_okay=False),
              help="Path to the .yang module to serve.")
@click.option("--search-path", "search_paths", multiple=True, type=click.Path(exists=True),
              help="Additional directories to search for imported modules.")
@click.option("--host", default="127.0.0.1", show_default=True)
@click.option("--port", default=8300, show_default=True, type=int)
@click.option("--seed", default=None, type=int,
              help="Seed for synthetic-state RNG. Same seed → same state.")
@click.option("--namespace", default=None,
              help="Override the module namespace for wire serialization.")
def serve(module_path: str, search_paths: tuple[str, ...], host: str, port: int,
          seed: int | None, namespace: str | None) -> None:
    """Serve a YANG module's synthetic state over NETCONF/TCP."""
    schema = load_module(module_path, list(search_paths) or None)
    state = StateGenerator(seed=seed).generate(schema)
    ns = namespace or f"urn:yangsim:{Path(module_path).stem}"

    click.echo(f"loaded module: {schema.name} ({_count(schema)} nodes)")
    click.echo(f"synthetic state seed: {seed if seed is not None else '(random)'}")

    server = NetconfServer(schema, state, module_namespace=ns)
    try:
        asyncio.run(server.serve(host, port))
    except KeyboardInterrupt:
        click.echo("\nshutting down", err=True)


@main.command()
@click.option("--host", default="127.0.0.1", show_default=True)
@click.option("--port", default=8300, show_default=True, type=int)
@click.option("--xpath", default=None, help="XPath filter (top-level only in v0.1).")
@click.option("--config-only", is_flag=True, help="Issue <get-config> instead of <get>.")
def probe_cmd(host: str, port: int, xpath: str | None, config_only: bool) -> None:
    """Probe a running yangsim-core server with a <get>."""
    try:
        out = asyncio.run(probe(host, port, xpath=xpath, config_only=config_only))
    except ConnectionRefusedError:
        click.echo(f"error: connection refused {host}:{port}", err=True)
        sys.exit(2)
    click.echo(out)


# click forbids hyphens in python names but we want `yangsim-core probe`:
probe_cmd.name = "probe"
main.add_command(probe_cmd)


def _count(node) -> int:
    return 1 + sum(_count(c) for c in node.children)


if __name__ == "__main__":
    main()
