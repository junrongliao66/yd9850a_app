from __future__ import annotations

import configparser
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class SystemConfig:
    port_com: str = "COM1"
    cmd_display: int = 0
    password: str = ""

    # sql
    emrs_enable: int = 0
    server_ip: str = "127.0.0.1"
    server_port: int = 3306
    server_user: str = "root"
    server_pass: str = ""
    server_database: str = ""
    server_station: str = ""

    # mes
    data_upload_mes: int = 0
    post_url: str = ""
    mes_plc_num: str = ""          # 设备编号 (追溯终端代码)
    mes_product1: str = ""         # 产品型号
    mes_custom_fields: str = ""

    # barcode rule
    barcode_rule: str = ""         # 条码规则 (识别码)


@dataclass
class TestConfig:
    pitchup: float = 2.0
    product_code: str = ""
    mode: int = 1
    current: float = 4000.0
    voltage1: float = 5.0
    voltage2: float = 0.0
    risetime: float = 1.0
    testtime: float = 5.0
    tiaomakg: int = 0
    tiaomagz: str = ""


def _read_ini(path: Path) -> configparser.ConfigParser:
    cp = configparser.ConfigParser()
    cp.optionxform = str  # keep case
    if path.exists():
        # try utf-8 then fallback to local default
        try:
            cp.read(path, encoding="utf-8")
        except UnicodeDecodeError:
            cp.read(path)
    return cp


def load_system_config(path: Path) -> SystemConfig:
    cp = _read_ini(path)
    cfg = SystemConfig()
    if cp.has_section("main"):
        cfg.port_com = cp.get("main", "port_COM", fallback=cfg.port_com)
        cfg.cmd_display = cp.getint("main", "cmd_display", fallback=cfg.cmd_display)
        cfg.password = cp.get("main", "password", fallback=cfg.password)
    if cp.has_section("sql"):
        cfg.emrs_enable = cp.getint("sql", "EmrsEnable", fallback=cfg.emrs_enable)
        cfg.server_ip = cp.get("sql", "ServerIP", fallback=cfg.server_ip)
        cfg.server_port = cp.getint("sql", "ServerPort", fallback=cfg.server_port)
        cfg.server_user = cp.get("sql", "ServerUser", fallback=cfg.server_user)
        cfg.server_pass = cp.get("sql", "ServerPass", fallback=cfg.server_pass)
        cfg.server_database = cp.get("sql", "ServerDatabase", fallback=cfg.server_database)
        cfg.server_station = cp.get("sql", "ServerStation", fallback=cfg.server_station)
    if cp.has_section("mes"):
        cfg.data_upload_mes = cp.getint("mes", "DataUploadMES", fallback=cfg.data_upload_mes)
        cfg.post_url = cp.get("mes", "PostUrl", fallback=cfg.post_url)
        cfg.barcode_rule = cp.get("mes", "BarcodeRule", fallback=cfg.barcode_rule)
        cfg.mes_plc_num = cp.get("mes", "PLCNum", fallback=cfg.mes_plc_num)
        cfg.mes_product1 = cp.get("mes", "Product1", fallback=cfg.mes_product1)
        cfg.mes_custom_fields = cp.get("mes", "CustomFields", fallback=cfg.mes_custom_fields)
    return cfg


def save_system_config(path: Path, cfg: SystemConfig) -> None:
    cp = _read_ini(path)
    if not cp.has_section("main"):
        cp.add_section("main")
    cp.set("main", "port_COM", cfg.port_com)
    cp.set("main", "cmd_display", str(int(cfg.cmd_display)))
    cp.set("main", "password", cfg.password)

    if not cp.has_section("sql"):
        cp.add_section("sql")
    cp.set("sql", "EmrsEnable", str(int(cfg.emrs_enable)))
    cp.set("sql", "ServerIP", cfg.server_ip)
    cp.set("sql", "ServerPort", str(int(cfg.server_port)))
    cp.set("sql", "ServerUser", cfg.server_user)
    cp.set("sql", "ServerPass", cfg.server_pass)
    cp.set("sql", "ServerDatabase", cfg.server_database)
    cp.set("sql", "ServerStation", cfg.server_station)

    if not cp.has_section("mes"):
        cp.add_section("mes")
    cp.set("mes", "DataUploadMES", str(int(cfg.data_upload_mes)))
    cp.set("mes", "PostUrl", cfg.post_url)
    cp.set("mes", "BarcodeRule", cfg.barcode_rule)
    cp.set("mes", "PLCNum", cfg.mes_plc_num)
    cp.set("mes", "Product1", cfg.mes_product1)
    cp.set("mes", "CustomFields", cfg.mes_custom_fields)

    with path.open("w", encoding="utf-8") as f:
        cp.write(f)


def load_test_config(path: Path) -> TestConfig:
    cp = _read_ini(path)
    cfg = TestConfig()
    if cp.has_section("main"):
        cfg.pitchup = cp.getfloat("main", "pitchup", fallback=cfg.pitchup)
        cfg.product_code = cp.get("main", "ProductCode", fallback=cfg.product_code)
        cfg.mode = cp.getint("main", "Mode", fallback=cfg.mode)
        cfg.current = cp.getfloat("main", "Current", fallback=cfg.current)
        cfg.voltage1 = cp.getfloat("main", "Voltage1", fallback=cfg.voltage1)
        cfg.voltage2 = cp.getfloat("main", "Voltage2", fallback=cfg.voltage2)
        cfg.risetime = cp.getfloat("main", "Risetime", fallback=cfg.risetime)
        cfg.testtime = cp.getfloat("main", "Testtime", fallback=cfg.testtime)
        cfg.tiaomakg = cp.getint("main", "tiaomakg", fallback=cfg.tiaomakg)
        cfg.tiaomagz = cp.get("main", "tiaomagz", fallback=cfg.tiaomagz)
    return cfg


def save_test_config(path: Path, cfg: TestConfig) -> None:
    cp = _read_ini(path)
    if not cp.has_section("main"):
        cp.add_section("main")
    cp.set("main", "pitchup", str(cfg.pitchup))
    cp.set("main", "ProductCode", cfg.product_code)
    cp.set("main", "Mode", str(int(cfg.mode)))
    cp.set("main", "Current", str(cfg.current))
    cp.set("main", "Voltage1", str(cfg.voltage1))
    cp.set("main", "Voltage2", str(cfg.voltage2))
    cp.set("main", "Risetime", str(cfg.risetime))
    cp.set("main", "Testtime", str(cfg.testtime))
    cp.set("main", "tiaomakg", str(int(cfg.tiaomakg)))
    cp.set("main", "tiaomagz", cfg.tiaomagz)

    with path.open("w", encoding="utf-8") as f:
        cp.write(f)

