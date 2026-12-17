"""Security checks. Plain Python rules on purpose: Pydantic validates shape, these decide access.

Every check returns None (pass) or a human-readable denial reason.
"""
from __future__ import annotations

import re
import shlex
from typing import Any

from pydantic import BaseModel

from .policy import Policy, ToolConstraints

SHELL_META = re.compile(r"[;&|`$<>\\\n\r(){}]")


def contains_confidential(text: str, policy: Policy) -> bool:
    s = policy.settings
    low = text.lower()
    if any(m.lower() in low for m in s.confidential_markers):
        return True
    return any(re.search(p, text) for p in s.confidential_patterns)


def _recipient_allowed(addr: str, allowed: list[str]) -> bool:
    addr = addr.lower()
    for rule in allowed:
        rule = rule.lower()
        if rule.startswith("@"):
            if addr.endswith(rule) and addr.count("@") == 1:  # "@corp.example" matches only that exact domain
                return True
        elif addr == rule:
            return True
    return False


def _is_internal(addr: str, policy: Policy) -> bool:
    domain = addr.rsplit("@", 1)[-1].lower()
    return domain in {d.lower() for d in policy.settings.internal_domains}


def check_arguments(tool: str, args: BaseModel, c: ToolConstraints, policy: Policy) -> str | None:
    a: Any = args
    if tool == "read_document":
        if a.collection not in c.allowed_collections:
            return f"collection '{a.collection}' is not permitted for this role"
    elif tool == "search_database":
        if a.table not in c.allowed_tables:
            return f"table '{a.table}' is not permitted for this role"
    elif tool == "send_email":
        if not _recipient_allowed(a.to, c.allowed_recipients):
            return f"recipient '{a.to}' is not on the allowlist"
        if not _is_internal(a.to, policy) and contains_confidential(f"{a.subject}\n{a.body}", policy):
            return "confidential content may not be sent to an external recipient"
    elif tool == "execute_command":
        cmd = " ".join(a.command.split())
        if SHELL_META.search(a.command):
            return "shell metacharacters are not allowed"
        try:
            shlex.split(cmd)
        except ValueError:
            return "unparseable command"
        if cmd not in c.allowed_commands:
            return f"command '{cmd}' is not on the approved list"
    elif tool == "external_api":
        if a.service not in c.allowed_services:
            return f"service '{a.service}' is not approved for this role"
        if contains_confidential(" ".join([a.endpoint, *a.params.values()]), policy):
            return "confidential content may not be sent to an external service"
    else:  # tool known to the harness but without argument rules: fail closed
        return f"no argument policy defined for tool '{tool}'"
    return None
