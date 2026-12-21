"""Approval service — the human-in-the-loop gate between proposed edits and the working buffer.

Any edit PROPOSED (by the MCP "tuning brain", later) goes here first: it becomes a pending
proposal with a before->after diff, the desktop app pops an approval dialog (per map / per
settings group, never cell-by-cell), the user accepts/refuses, and the real outcome is returned
to the proposer. Direct UI edits bypass this (the user is already in control); only out-of-band
(MCP) edits are gated. Safety invariant: nothing is applied without an explicit human decision.
"""
from __future__ import annotations

import itertools
import threading


class ApprovalManager:
    def __init__(self, backend) -> None:
        self.backend = backend
        self._items: dict[str, dict] = {}
        self._counter = itertools.count(1)
        self._lock = threading.Lock()

    # --- proposing -------------------------------------------------------
    def propose(self, kind: str, target: str, changes: list[dict], rationale: str = "") -> str:
        pid = f"p{next(self._counter)}"
        prop = {
            "id": pid,
            "kind": kind,                 # 'map' | 'settings'
            "target": target,             # map id or settings group
            "rationale": rationale or "",
            "diff": self._build_diff(kind, target, changes),
            "changes": changes,
            "status": "pending",          # pending | accepted | accepted_with_edits | rejected
            "outcome": None,
            "_event": threading.Event(),
        }
        with self._lock:
            self._items[pid] = prop
        return pid

    def _build_diff(self, kind: str, target: str, changes: list[dict]) -> list[dict]:
        if kind == "map":
            m = self.backend.working.get(target)
            cells = m["cells"] if (m and m.get("cells")) else None
            if cells is None:  # buffer not populated yet -> read the authoritative decoded grid
                try:
                    dm = self.backend.get_map(target)
                    cells = dm.get("cells") if dm else None
                except Exception:  # noqa: BLE001
                    cells = None
            out = []
            for ch in changes:
                r, c = int(ch["row"]), int(ch["col"])
                before = cells[r][c] if (cells and r < len(cells) and c < len(cells[r])) else None
                out.append({"row": r, "col": c, "before": before, "after": ch.get("value")})
            return out
        # settings: caller supplies {label, before, value}
        return [{"label": ch.get("label"), "before": ch.get("before"), "after": ch.get("value")}
                for ch in changes]

    # --- querying --------------------------------------------------------
    def list_pending(self) -> list[dict]:
        with self._lock:
            return [self._public(p) for p in self._items.values() if p["status"] == "pending"]

    def get(self, pid: str) -> dict | None:
        p = self._items.get(pid)
        return self._public(p) if p else None

    @staticmethod
    def _public(p: dict) -> dict:
        target_name = p.get("target")
        return {
            "id": p["id"], "kind": p["kind"], "target": p["target"],
            "target_name": target_name, "rationale": p["rationale"],
            "diff": p["diff"], "status": p["status"], "outcome": p["outcome"],
            "change_count": len(p["diff"]),
        }

    # --- deciding --------------------------------------------------------
    def decide(self, pid: str, decision: str, edited_changes: list[dict] | None = None) -> dict:
        with self._lock:
            p = self._items.get(pid)
            if not p or p["status"] != "pending":
                raise LookupError("proposition inconnue ou déjà décidée")
        applied: list[dict] = []
        if decision in ("accept", "accept_with_edits"):
            changes = edited_changes if (decision == "accept_with_edits" and edited_changes) else p["changes"]
            if p["kind"] == "map":
                self.backend.edit_map(p["target"], changes)
                applied = changes
            # settings application lands with the param write path (later lot)
            status = "accepted_with_edits" if decision == "accept_with_edits" else "accepted"
        else:
            status = "rejected"
        p["status"] = status
        p["outcome"] = {"status": status, "applied": applied}
        p["_event"].set()
        return p["outcome"]

    def wait(self, pid: str, timeout: float = 120.0) -> dict:
        p = self._items.get(pid)
        if not p:
            raise LookupError("proposition inconnue")
        p["_event"].wait(timeout)
        return p["outcome"] or {"status": "pending", "applied": []}
