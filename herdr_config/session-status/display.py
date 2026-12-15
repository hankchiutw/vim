"""Fit trusted session counts and leased source tokens into one Space row."""

import re

from sessions import STATES, TOOLS, groups


MR_ICONS = {
    "📝 Draft": "📝", "⚠️ Conflict": "💥", "🔴 CI Failed": "❌",
    "🟡 CI Running": "⏳", "🟢 Ready": "✅", "⚪ Open": "👀", "🟣 Merged": "🔀",
}


def cells(value):
    return sum(1 if char.isascii() or char == "⠀" else 2 for char in value)


def leased(tokens, name, now):
    value = tokens.get(name, "")
    deadline = tokens.get(name + "_expires_at_ms", "")
    if not isinstance(deadline, str) or not re.fullmatch(r"[0-9]{1,16}", deadline):
        return "", None
    deadline = int(deadline)
    ttl = 180000 if name == "gitlab_mr" else 900000
    if not isinstance(value, str) or not now < deadline <= now + ttl:
        return "", None
    return value, deadline


def fit_activity(grouped, subagents, budget):
    pieces = [TOOLS[tool] + "".join(labels) for tool, labels in grouped.items()]
    if subagents:
        pieces.append(subagents)
    spare = budget - sum(map(cells, pieces))
    if spare < 0:
        return None
    return " ".join(pieces[:spare + 1]) + "".join(pieces[spare + 1:])


def reduce_activity(grouped):
    priority = list(STATES.values())
    extra = [tool for tool, labels in grouped.items() if len(labels) > 1]
    counted = [tool for tool, labels in grouped.items() if len(labels[0]) > 1]
    candidates = extra or counted or list(grouped)
    tool = max(reversed(candidates), key=lambda t: priority.index(grouped[t][-1][0]))
    if not extra and counted:
        grouped[tool][0] = grouped[tool][0][0]
    else:
        grouped[tool].pop()
        if not grouped[tool]:
            del grouped[tool]


def display(counts, nested, tokens, now):
    """Return each display token's text and absolute expiry in milliseconds."""
    # shortcut: budgets assume sidebar_width = 30, revisit if clients expose their width.
    budget = 18 if nested else 23
    grouped = groups(counts)
    mr, mr_deadline = leased(tokens, "gitlab_mr", now)
    match = re.fullmatch(r"(![1-9][0-9]*) (.+)", mr)
    icon = MR_ICONS.get(match[2]) if match else None
    subagents, sub_deadline = leased(tokens, "agy_subagents", now)
    if not re.fullmatch(r"\+[1-9][0-9]*", subagents) or len(subagents) > budget - (2 if icon else 0):
        subagents, sub_deadline = "", None

    if not icon:
        # Herdr inserts " · " between two nonempty tokens.
        available = budget - (len(subagents) + 3 if subagents else 0)
        while (left := fit_activity(grouped, "", max(0, available))) is None:
            reduce_activity(grouped)
        return {"space_status": (left, None),
                "space_subagents": (subagents, sub_deadline)}

    number = match[1]
    right = number + " " + icon
    gap = 1 if grouped or subagents else 0
    left = fit_activity(grouped, subagents, budget - cells(right) - gap)
    if left is None:
        right = number + icon
        available = budget - cells(right)
        left = fit_activity(grouped, subagents, available - gap)
        if left is None:
            left = fit_activity(grouped, subagents, available)
    if left is None:
        right = icon
        while (left := fit_activity(grouped, subagents, budget - cells(icon))) is None:
            reduce_activity(grouped)

    padding = budget - cells(left) - cells(right)
    # Herdr trims ordinary leading spaces but preserves the one-cell braille blank.
    if not left and padding:
        left, padding = "⠀", padding - 1
    deadline = min(mr_deadline, sub_deadline) if subagents else mr_deadline
    return {"space_status": (left + " " * padding + right, deadline), "space_subagents": ("", None)}
