"""Curated reference-design blocks. The LLM only chooses blocks and their parameters; it never picks pins or nets.
Each block adds components wired by net name through a Ctx that allocates references and free MCU GPIOs.
Pin maps come from the KiCad symbols and are checked by the schematic writer and ERC."""
from dataclasses import dataclass, field
from typing import Callable

from .guardrails import MAX_BLOCKS, safe_text
from .ir import Component, Design

R, C = "Device:R", "Device:C"
FP_R, FP_C, FP_C_BIG = ("Resistor_SMD:R_0603_1608Metric", "Capacitor_SMD:C_0603_1608Metric",
                        "Capacitor_SMD:C_0805_2012Metric")
FP_LED, FP_SW = "LED_SMD:LED_0603_1608Metric", "Button_Switch_SMD:SW_SPST_PTS810"
FP_HDR = "Connector_PinHeader_2.54mm:PinHeader_1x{n:02d}_P2.54mm_Vertical"

# ESP32-C3-WROOM-02 pads that are free after the core block (IO2/8/9 strapping, IO4/5 I2C, IO20/21 UART are used)
ESP32C3_GPIO = {"IO0": "18", "IO1": "17", "IO3": "15", "IO6": "5", "IO7": "6", "IO10": "10", "IO18": "13", "IO19": "14"}


@dataclass
class Ctx:
    """Per-design allocator: reference designators, free GPIOs, and the MCU that owns them."""
    counts: dict = field(default_factory=dict)
    mcu: Component | None = None
    gpio_pool: dict = field(default_factory=dict)  # gpio name -> pad number on the MCU
    gpio_used: list = field(default_factory=list)  # (gpio name, net)

    analog_inputs: int = 0  # reserve ADC-capable pins before allocating digital peripherals
    analog_pads: list[str] = field(default_factory=list)

    def ref(self, prefix: str) -> str:
        self.counts[prefix] = self.counts.get(prefix, 0) + 1
        return f"{prefix}{self.counts[prefix]}"

    def res(self, value: str, a: str, b: str) -> Component:
        return Component(ref=self.ref("R"), symbol=R, value=value, footprint=FP_R, pins={"1": a, "2": b})

    def cap(self, value: str, a: str, b: str, big: bool = False) -> Component:
        return Component(ref=self.ref("C"), symbol=C, value=value, footprint=FP_C_BIG if big else FP_C, pins={"1": a, "2": b})

    def gpio(self, net: str) -> str:
        """Reserve the next free MCU GPIO for `net`; the assembler wires the pad."""
        if self.mcu is None:
            raise ValueError("a peripheral needs a GPIO but no MCU block comes before it")
        free = [g for g in self.gpio_pool if g not in {u[0] for u in self.gpio_used}]
        if not free:
            raise ValueError(f"no free GPIO left for {net}")
        self.gpio_used.append((free[0], net))
        self.mcu.pins[self.gpio_pool[free[0]]] = net
        return free[0]


def usb_c_power(ctx: Ctx, vbus="VBUS", gnd="GND") -> list[Component]:
    """USB-C power-only receptacle; 5.1k on CC1/CC2 so a host/charger supplies 5 V."""
    return [Component(
        ref=ctx.ref("J"), symbol="Connector:USB_C_Receptacle_PowerOnly_6P", value="USB-C power",
        footprint="Connector_USB:USB_C_Receptacle_GCT_USB4125-xx-x_6P_TopMnt_Horizontal", edge="bottom",
        pins={"A9": vbus, "B9": vbus, "A12": gnd, "B12": gnd, "SH": gnd, "A5": "CC1", "B5": "CC2"}),
        ctx.res("5.1k", "CC1", gnd), ctx.res("5.1k", "CC2", gnd)]


def ldo_3v3(ctx: Ctx, vin="VBUS", vout="3V3", gnd="GND") -> list[Component]:
    return [Component(ref=ctx.ref("U"), symbol="Regulator_Linear:AMS1117-3.3", value="AMS1117-3.3", mpn="AMS1117-3.3",
                      footprint="Package_TO_SOT_SMD:SOT-223-3_TabPin2", pins={"3": vin, "2": vout, "1": gnd}),
            ctx.cap("10uF", vin, gnd, big=True), ctx.cap("22uF", vout, gnd, big=True)]


def esp32c3_core(ctx: Ctx, v="3V3", gnd="GND") -> list[Component]:
    """ESP32-C3-WROOM-02 (pre-certified module): decoupling, EN reset circuit + button, BOOT (IO9) pull-up + button,
    UART header for flashing. IO4=SDA, IO5=SCL. Spare GPIOs go to peripherals through ctx.gpio()."""
    u = Component(ref=ctx.ref("U"), symbol="RF_Module:ESP32-C3-WROOM-02", value="ESP32-C3-WROOM-02",
                  mpn="ESP32-C3-WROOM-02-N4", footprint="RF_Module:ESP32-C3-WROOM-02", edge="top", antenna=True,
                  pins={"1": v, "9": gnd, "19": gnd, "2": "EN", "8": "BOOT", "11": "ESP_RX", "12": "ESP_TX",
                        "3": "SDA", "4": "SCL", "16": "IO2", "7": "IO8"})
    ctx.mcu, ctx.gpio_pool = u, dict(ESP32C3_GPIO)
    ctx.analog_pads = [ctx.gpio_pool.pop(gpio) for gpio in ("IO3", "IO1")[:ctx.analog_inputs]]
    return [
        u,
        ctx.res("10k", v, "IO2"), ctx.res("10k", v, "IO8"),  # strapping pins: Espressif minimal-system pull-ups (verify vs datasheet)
        ctx.cap("100nF", v, gnd), ctx.cap("10uF", v, gnd, big=True),
        ctx.res("10k", v, "EN"), ctx.cap("1uF", "EN", gnd),
        Component(ref=ctx.ref("SW"), symbol="Switch:SW_Push", value="RESET", footprint=FP_SW, pins={"1": "EN", "2": gnd}),
        ctx.res("10k", v, "BOOT"),
        Component(ref=ctx.ref("SW"), symbol="Switch:SW_Push", value="BOOT", footprint=FP_SW, pins={"1": "BOOT", "2": gnd}),
        Component(ref=ctx.ref("J"), symbol="Connector:Conn_01x03_Pin", value="UART", footprint=FP_HDR.format(n=3),
                  pins={"1": gnd, "2": "ESP_TX", "3": "ESP_RX"}),
    ]


def pico_core(ctx: Ctx) -> list[Component]:
    pins = {pad: "GND" for pad in ("3", "8", "13", "18", "23", "28", "38")}
    pins.update({"36": "3V3"})
    pico = Component(ref=ctx.ref("U"), symbol="MCU_Module:RaspberryPi_Pico", value="Raspberry Pi Pico",
                     mpn="SC0915", footprint="Module:RaspberryPi_Pico_Common_SMD", edge="top", pins=pins)
    ctx.mcu = pico
    ctx.gpio_pool = {f"GP{i}": str(pad) for i, pad in enumerate((1, 2, 4, 5, 6, 7, 9, 10, 11, 12,
                                                                  14, 15, 16, 17, 19, 20, 21, 22, 24, 25, 26, 27, 29))
                     if i not in (4, 5)}
    ctx.analog_pads = ["31", "32"][:ctx.analog_inputs]
    return [pico]


def i2c_header(ctx: Ctx, v="3V3", gnd="GND") -> list[Component]:
    if ctx.mcu and ctx.mcu.symbol == "MCU_Module:RaspberryPi_Pico":
        ctx.mcu.pins.update({"6": "SDA", "7": "SCL"})
    return [Component(ref=ctx.ref("J"), symbol="Connector:Conn_01x04_Pin", value="I2C sensor", footprint=FP_HDR.format(n=4),
                      pins={"1": v, "2": gnd, "3": "SDA", "4": "SCL"}),
            ctx.res("4.7k", v, "SDA"), ctx.res("4.7k", v, "SCL")]


def sensor_input(ctx: Ctx, net: str) -> None:
    if ctx.mcu is None:
        raise ValueError("sensor input requires a controller first")
    ctx.mcu.pins[ctx.analog_pads.pop(0)] = net


def board_temperature(ctx: Ctx) -> list[Component]:
    sensor_input(ctx, "TEMP_ADC")
    return [ctx.res("10k", "3V3", "TEMP_ADC"),
            Component(ref=ctx.ref("TH"), symbol="Device:Thermistor_NTC", value="10k NTC",
                      footprint=FP_R, pins={"1": "TEMP_ADC", "2": "GND"})]


def analog_sensor_header(ctx: Ctx) -> list[Component]:
    sensor_input(ctx, "SENSOR_ADC")
    return [Component(ref=ctx.ref("J"), symbol="Connector:Conn_01x03_Pin", value="Analog sensor",
                      footprint=FP_HDR.format(n=3), pins={"1": "3V3", "2": "GND", "3": "SENSOR_ADC"})]


def status_led(ctx: Ctx, v="3V3", gnd="GND", label="LED") -> list[Component]:
    """LED + series resistor, driven by a free MCU GPIO (net named LEDn)."""
    ctx.counts["_led"] = ctx.counts.get("_led", 0) + 1
    net, anode = f"LED{ctx.counts['_led']}", f"LED{ctx.counts['_led']}_A"
    ctx.gpio(net)
    return [ctx.res("1k", net, anode),
            Component(ref=ctx.ref("D"), symbol="Device:LED", value=label, footprint=FP_LED, pins={"2": anode, "1": gnd})]


def user_button(ctx: Ctx, v="3V3", gnd="GND", label="USER") -> list[Component]:
    """Push button to GND on a free GPIO, with a 10k pull-up."""
    ctx.counts["_btn"] = ctx.counts.get("_btn", 0) + 1
    net = f"BTN{ctx.counts['_btn']}"
    ctx.gpio(net)
    return [Component(ref=ctx.ref("SW"), symbol="Switch:SW_Push", value=label, footprint=FP_SW, pins={"1": net, "2": gnd}),
            ctx.res("10k", v, net)]


@dataclass
class Block:
    fn: Callable
    desc: str
    requires: tuple = ()  # nets that another block must provide
    provides: tuple = ()
    power_nets: tuple = ()  # driven from off-board (get PWR_FLAG)
    unique: bool = True
    params: str = ""  # human-readable, shown to the model
    keys: tuple = ()  # the only parameter names accepted


BLOCKS: dict[str, Block] = {
    "pico_core": Block(pico_core, "Original Raspberry Pi Pico (RP2040) soldered to a carrier. Built-in micro-USB power/data and 3.3 V regulator. No wireless.", provides=("3V3",)),
    "usb_c_power": Block(usb_c_power, "USB-C power-only input (5 V on VBUS). Sits on a board edge with a wall opening.",
                         provides=("VBUS",), power_nets=("VBUS", "GND")),
    "ldo_3v3": Block(ldo_3v3, "AMS1117 3.3 V regulator from VBUS (800 mA).", requires=("VBUS",), provides=("3V3",)),
    "esp32c3_core": Block(esp32c3_core, "ESP32-C3 WiFi/BLE module with reset/boot buttons, UART flashing header and spare "
                          "GPIOs (8 free). Needs 3V3. Include exactly one MCU block.", requires=("3V3",)),
    "i2c_header": Block(i2c_header, "4-pin I2C header (3V3, GND, SDA, SCL) with pull-ups, for any I2C sensor or display.",
                        requires=("3V3",)),
    "board_temperature": Block(board_temperature, "Onboard 10k NTC divider for measuring PCB temperature with the MCU ADC.",
                               requires=("3V3",)),
    "analog_sensor_header": Block(analog_sensor_header, "3-pin header for an external 3.3 V analog sensor or soil probe. Requires an external module.",
                                 requires=("3V3",)),
    "status_led": Block(status_led, "One populated onboard LED and series resistor on its own GPIO. Use once per LED wanted.", requires=("3V3",), unique=False,
                        params='{"label": "green"}', keys=("label",)),
    "user_button": Block(user_button, "One populated onboard push button on its own GPIO with pull-up. Use once per button wanted.",
                         requires=("3V3",), unique=False, params='{"label": "USER"}', keys=("label",)),
}


def catalog_text() -> str:
    """The block list as shown to the model."""
    return "\n".join(f'- {k}: {b.desc}' + (f" params {b.params}" if b.params else "") for k, b in BLOCKS.items())


def assemble(name: str, items: list[tuple[str, dict]]) -> Design:
    """Blocks -> Design IR. Raises ValueError with an actionable message (it is fed back to the model)."""
    if len(items) > MAX_BLOCKS:
        raise ValueError(f"{len(items)} blocks is over the limit of {MAX_BLOCKS}")
    ctx, comps, provided, power = Ctx(), [], set(), []
    block_ids = {bid for bid, _ in items}
    ctx.analog_inputs = len(block_ids & {"board_temperature", "analog_sensor_header"})
    if "pico_core" in block_ids and block_ids & {"esp32c3_core", "usb_c_power", "ldo_3v3"}:
        raise ValueError("Pico uses its onboard USB and regulator. Choose one controller and its own power circuit.")
    seen: set[str] = set()
    for bid, params in items:
        if bid not in BLOCKS:
            raise ValueError(f"unknown block '{bid}'. Available: {', '.join(BLOCKS)}")
        b = BLOCKS[bid]
        if b.unique and bid in seen:
            raise ValueError(f"block '{bid}' can only be used once")
        seen.add(bid)
        missing = [n for n in b.requires if n not in provided]
        if missing:
            raise ValueError(f"block '{bid}' needs net {missing[0]} first; add a block that provides it before '{bid}'")
        extra = set(params) - set(b.keys)
        if extra:
            raise ValueError(f"block '{bid}' does not accept parameter(s) {sorted(extra)}; allowed: {list(b.keys) or 'none'}")
        comps += b.fn(ctx, **{k: safe_text(v) for k, v in params.items()})  # strings end up in KiCad files
        provided |= set(b.provides)
        power += [n for n in b.power_nets if n not in power]
    if ctx.mcu is None:
        raise ValueError("no MCU block: choose esp32c3_core or pico_core")
    return Design(name=name, components=comps, power_nets=power)


def esp32_sensor_node() -> Design:
    return assemble("esp32_node", [("usb_c_power", {}), ("ldo_3v3", {}), ("esp32c3_core", {}), ("i2c_header", {})])
