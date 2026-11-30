"""Curated reference-design blocks. Each returns components wired by net name; designs are unions of blocks.
Pin maps come from the KiCad symbols and are checked by the schematic writer and ERC."""
from .ir import Component, Design

R = "Device:R"
C = "Device:C"
FP_R, FP_C, FP_C_BIG = ("Resistor_SMD:R_0603_1608Metric", "Capacitor_SMD:C_0603_1608Metric",
                        "Capacitor_SMD:C_0805_2012Metric")
_n = {"R": 0, "C": 0}


def _ref(kind: str) -> str:
    _n[kind] += 1
    return f"{kind}{_n[kind]}"


def res(value: str, a: str, b: str) -> Component:
    return Component(ref=_ref("R"), symbol=R, value=value, footprint=FP_R, pins={"1": a, "2": b})


def cap(value: str, a: str, b: str, big: bool = False) -> Component:
    return Component(ref=_ref("C"), symbol=C, value=value, footprint=FP_C_BIG if big else FP_C, pins={"1": a, "2": b})


def usb_c_power(vbus="VBUS", gnd="GND") -> list[Component]:
    """USB-C power-only receptacle; 5.1k on CC1/CC2 so a host/charger supplies 5 V."""
    return [Component(
        ref="J1", symbol="Connector:USB_C_Receptacle_PowerOnly_6P", value="USB-C power",
        footprint="Connector_USB:USB_C_Receptacle_GCT_USB4125-xx-x_6P_TopMnt_Horizontal",
        edge="bottom", pins={"A9": vbus, "B9": vbus, "A12": gnd, "B12": gnd, "SH": gnd, "A5": "CC1", "B5": "CC2"}),
        res("5.1k", "CC1", gnd), res("5.1k", "CC2", gnd)]


def ldo_3v3(vin="VBUS", vout="3V3", gnd="GND") -> list[Component]:
    return [Component(ref="U1", symbol="Regulator_Linear:AMS1117-3.3", value="AMS1117-3.3", mpn="AMS1117-3.3",
                      footprint="Package_TO_SOT_SMD:SOT-223-3_TabPin2", pins={"3": vin, "2": vout, "1": gnd}),
            cap("10uF", vin, gnd, big=True), cap("22uF", vout, gnd, big=True)]


def esp32c3_core(v="3V3", gnd="GND") -> list[Component]:
    """ESP32-C3-WROOM-02 (pre-certified module): decoupling, EN reset circuit + button, BOOT (IO9) pull-up + button,
    UART header for flashing. Exposes IO4=SDA, IO5=SCL via nets."""
    return [
        Component(ref="U2", symbol="RF_Module:ESP32-C3-WROOM-02", value="ESP32-C3-WROOM-02", mpn="ESP32-C3-WROOM-02-N4",
                  footprint="RF_Module:ESP32-C3-WROOM-02", edge="top", antenna=True,
                  pins={"1": v, "9": gnd, "19": gnd, "2": "EN", "8": "BOOT", "11": "ESP_RX", "12": "ESP_TX",
                        "3": "SDA", "4": "SCL", "16": "IO2", "7": "IO8"}),
        res("10k", v, "IO2"), res("10k", v, "IO8"),  # strapping pins: Espressif minimal-system pull-ups (verify vs datasheet)
        cap("100nF", v, gnd), cap("10uF", v, gnd, big=True),
        res("10k", v, "EN"), cap("1uF", "EN", gnd),
        Component(ref="SW1", symbol="Switch:SW_Push", value="RESET", footprint="Button_Switch_SMD:SW_SPST_PTS810",
                  pins={"1": "EN", "2": gnd}),
        res("10k", v, "BOOT"),
        Component(ref="SW2", symbol="Switch:SW_Push", value="BOOT", footprint="Button_Switch_SMD:SW_SPST_PTS810",
                  pins={"1": "BOOT", "2": gnd}),
        Component(ref="J2", symbol="Connector:Conn_01x03_Pin", value="UART",
                  footprint="Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical",
                  pins={"1": gnd, "2": "ESP_TX", "3": "ESP_RX"}),
    ]


def i2c_header(v="3V3", gnd="GND") -> list[Component]:
    return [Component(ref="J3", symbol="Connector:Conn_01x04_Pin", value="I2C sensor",
                      footprint="Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical",
                      pins={"1": v, "2": gnd, "3": "SDA", "4": "SCL"}),
            res("4.7k", v, "SDA"), res("4.7k", v, "SCL")]


def esp32_sensor_node() -> Design:
    _n.update(R=0, C=0)
    comps = usb_c_power() + ldo_3v3() + esp32c3_core() + i2c_header()
    return Design(name="esp32_node", power_nets=["VBUS", "GND"], components=comps)
