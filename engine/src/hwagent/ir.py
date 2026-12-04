"""Design IR: the single source of truth. Components + pin->net connections; everything else derives from it."""
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class Component(BaseModel):
    ref: str  # R1, U1...
    symbol: str  # KiCad "Lib:Name", e.g. "Device:R"
    value: str = ""
    footprint: str = ""
    mpn: str = ""
    pins: dict[str, str]  # pin number -> net name
    edge: str = ""  # pin to a board edge on the PCB: top|bottom|left|right
    rotation: int = 0  # degrees, applied before edge placement
    antenna: bool = False  # radio module: keep copper out of the pad-free end, which must sit at its edge


LidDetail = Literal["plain", "perimeter_groove"]


class Design(BaseModel):
    name: str
    components: list[Component]
    lid_detail: LidDetail = "plain"
    corner_radius_mm: float = Field(default=2.0, ge=1.2, le=3.2)
    aspect_ratio: float = Field(default=1.15, ge=0.65, le=1.8)
    power_nets: list[str] = Field(default_factory=list)  # nets driven from off-board (get PWR_FLAG)

    @model_validator(mode="after")
    def _check(self):
        refs = [c.ref for c in self.components]
        dup = {r for r in refs if refs.count(r) > 1}
        if dup:
            raise ValueError(f"duplicate refs: {sorted(dup)}")
        return self

    def nets(self) -> dict[str, list[tuple[str, str]]]:
        n: dict[str, list[tuple[str, str]]] = {}
        for c in self.components:
            for pin, net in c.pins.items():
                n.setdefault(net, []).append((c.ref, pin))
        return n

    def lonely_nets(self) -> list[str]:
        return [k for k, v in self.nets().items() if len(v) < 2 and k not in self.power_nets]
