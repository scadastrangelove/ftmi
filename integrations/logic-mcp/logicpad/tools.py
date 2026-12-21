"""MCP tools for passive inventory and the opt-in local control surface."""

import atexit
from typing import Annotated, Any, Literal

from mcp.types import ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from . import Surface
from .inventory import Inventory
from .report import LiveReport

Result = dict[str, Any]
Window = Annotated[str, Field(min_length=1, max_length=512)]
Query = Annotated[str, Field(max_length=180)]
Number = Annotated[int, Field(strict=True, ge=1, le=100000)]
Port = Annotated[int, Field(strict=True, ge=1024, le=65535)]
READ = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
ACTION = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)


class Edit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    handle: Annotated[str, Field(min_length=1, max_length=64)]
    value: Annotated[float, Field(strict=True, allow_inf_nan=False)]
    mode: Literal["normalized", "delta", "step127", "eq_db", "pan"] = "normalized"


def register(mcp, request, lock):
    pad = Surface(request)
    atexit.register(pad.close)
    inventory = Inventory(request, pad)
    live = LiveReport(inventory, lock)
    atexit.register(live.close)

    @mcp.tool(annotations=READ)
    def logic_inventory(
        section: Literal[
            "summary", "units", "tracks", "routes", "editors", "controls", "pages", "probes"
        ] = "summary",
        query: Query = "",
        offset: Annotated[int, Field(ge=0, le=100000)] = 0,
        limit: Annotated[int, Field(ge=1, le=100)] = 40,
    ) -> Result:
        """Discover this Mac's registered Audio Units and LogicPad assignments, visible tracks and previously observed Inspector strips. Includes current pad feedback only if open. Select a track manually then refresh to accumulate inserts. Use pages for scanned plug-in parameters, probes for isolated AU declarations. No selection, plug-in instantiation or windows. Items are searchable and paginated."""
        with lock:
            return inventory.query(section, query, offset, limit)

    @mcp.tool(annotations=ACTION)
    def logic_inventory_report(
        action: Literal["export", "live", "close"] = "export", apply: StrictBool = False
    ) -> Result:
        """Preview or export private HTML and JSON under ~/Library/Application Support/FTMI/Inventories. Live starts a read-only localhost dashboard for this MCP session. Close stops it. Includes project labels. No upload or browser launch."""
        if not apply:
            return dict(result="preview", action=action, applied=False)
        with lock:
            if action == "live":
                return live.open()
            if action == "close":
                return live.close()
            return inventory.export()

    @mcp.tool(annotations=ACTION)
    def logic_inventory_walk(
        window: Window,
        numbers: Annotated[list[Number], Field(min_length=1, max_length=32)],
        apply: StrictBool = False,
    ) -> Result:
        """Preview or inspect 1–32 specified visible tracks by changing selection. Can affect auto-arm. Requires stopped transport, one selection, Inspector, no pad or editors. Restores original selection on a confirmed pass. Stops on uncertainty. Only apply on explicit request."""
        with lock:
            return inventory.walk(window, numbers, apply)

    @mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=True))
    def logic_unit_probe(unit_id: Window, name: Window, apply: StrictBool = False) -> Result:
        """Preview or instantiate ONE explicitly trusted registered effect or instrument in a separate helper. Runs vendor code, may show UI. Returns declared global parameter metadata via inventory section probes. No access to live plug-in values. Require explicit permission before apply."""
        with lock:
            return inventory.probe(unit_id, name, apply)

    @mcp.tool(annotations=ACTION)
    def logic_pad(
        action: Literal["status", "open", "close"] = "status",
        receiver: Port = 17931,
        port: Port = 7000,
        apply: StrictBool = False,
    ) -> Result:
        """Check status or preview opening/closing the local LogicPad surface. Opening with apply=true advertises only on this Mac and can trigger Logic's Add dialog. Wait for feedback before using controls. Close after use."""
        with lock:
            return pad.connect(action, receiver, port, apply)

    @mcp.tool(annotations=ACTION)
    def logic_pad_navigate(
        window: Window,
        action: Literal["page", "bank_previous", "bank_next", "select", "insert", "next", "previous"],
        page: Annotated[int, Field(ge=1, le=5)] | None = None,
        index: Annotated[int, Field(ge=1, le=12)] | None = None,
        number: Number | None = None,
        name: Window | None = None,
        allow_editor: StrictBool = False,
        apply: StrictBool = False,
    ) -> Result:
        """Preview navigation. Pages 1 mixer, 2 sends, 3 channel/FX, 4 existing Channel EQ, 5 instrument. For pages 3–5 confirm number and track name. For insert use index plus number and exact slot label as name. These require explicit allow_editor. Logic can briefly show an editor. The helper checks for pre-existing dialogs and attempts to dismiss just the new matching editor. Select uses number and exact track name. Next/previous step parameter pages. Check feedback after each action."""
        with lock:
            return pad.navigate(window, action, page, index, number, name, allow_editor, apply)

    @mcp.tool(annotations=READ)
    def logic_mixer(query: Query = "") -> Result:
        """Read current LogicPad mixer bank (1) or pan and sends (2). Returns fresh edit handles on matched tracks."""
        with lock:
            return pad.view("mixer", query)

    @mcp.tool(annotations=READ)
    def logic_channel(query: Query = "") -> Result:
        """Read the selected channel, sends, insert labels, active switches, automation and FX feedback on page 3."""
        with lock:
            return pad.view("channel", query)

    @mcp.tool(annotations=READ)
    def logic_eq(query: Query = "") -> Result:
        """Read the existing Channel EQ bands on page 4. Search by band, display or label. No editor opened."""
        with lock:
            return pad.view("eq", query)

    @mcp.tool(annotations=READ)
    def logic_plugin_parameters(query: Query = "") -> Result:
        """Read up to 16 live parameter positions for the current channel insert and parameter page (3)."""
        with lock:
            return pad.view("plugin", query)

    @mcp.tool(annotations=READ)
    def logic_instrument_parameters(query: Query = "") -> Result:
        """Read up to 24 active parameter positions on this instrument page (5)."""
        with lock:
            return pad.view("instrument", query)

    @mcp.tool(annotations=READ)
    def logic_meters() -> Result:
        """Read playhead, timestamped LogicPad clock and available strip peak and gain reduction displays. Displays can hold."""
        with lock:
            return pad.meters()

    @mcp.tool(annotations=ACTION)
    def logic_set_controls(
        window: Window,
        edits: Annotated[list[Edit], Field(min_length=1, max_length=32)],
        apply: StrictBool = False,
    ) -> Result:
        """Preview or change specific controls via recent handles. Modes normalized 0..1, delta in normalized units, step127 for relative integer steps on a confirmed 127-step plug-in control, eq_db for EQ gain, pan -64..63. Switches take 0 or 1. Stopped transport only. Read actual and display after every edit. Batch changes can be partial. Never retry a missing reply blindly."""
        with lock:
            return pad.edit(window, [e.model_dump() for e in edits], apply)

    @mcp.tool(annotations=ACTION)
    def logic_parameter_scan(
        window: Window, max_pages: Annotated[int, Field(ge=1, le=24)] = 4, apply: StrictBool = False
    ) -> Result:
        """Preview or page forward on the current insert or instrument only. Tries to restore the initial parameter page if stable. May change the plug-in view. No knob changes. Search results with logic_inventory section pages."""
        with lock:
            pad.state(window, True)
            if pad.page not in (3, 5):
                raise ValueError("Choose the channel or instrument page first.")
            current = inventory.snapshot()
            if current.get("project", {}).get("window") != window:
                raise ValueError("Could not confirm the project for this scan.")
            info = pad.view("plugin" if pad.page == 3 else "instrument", issue=False)
            info.pop("controls")
            if (
                not info["tracks"][0]["matched"]
                or not info.get("strip")
                or (pad.page == 3 and not info.get("insert"))
            ):
                raise ValueError("Select an unambiguous strip and plug-in before scanning.")
            if not apply:
                return dict(result="preview", applied=False, target=info, max_pages=max_pages)
            result = pad.scan(window, max_pages)
            pages = result.pop("pages")
            inventory.record(info, pages)
            result["pages"] = [dict(page=p["page"], controls=len(p["controls"])) for p in pages]
            return result

    return inventory
