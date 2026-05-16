from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
from typing import Iterable, Optional


class ParamKind(IntEnum):
    AC_WITHSTAND = 0xA0  # 交流耐压
    DC_WITHSTAND = 0xA1  # 直流耐压
    INSULATION = 0xA2  # 绝缘电阻


class SortResult(IntEnum):
    NORMAL_MEASURE = 0x90
    PASS_ = 0x91
    I_UPPER_ALARM = 0x92
    I_LOWER_ALARM = 0x93
    ARC_ALARM = 0x97
    OVERCURRENT = 0x98
    BREAKDOWN = 0x9A
    ABORTED = 0x9B
    R_UPPER_ALARM = 0x9C
    R_LOWER_ALARM = 0x9D


SORT_RESULT_TEXT: dict[int, str] = {
    SortResult.NORMAL_MEASURE: "正常测量",
    SortResult.PASS_: "测试通过",
    SortResult.I_UPPER_ALARM: "电流上限报警",
    SortResult.I_LOWER_ALARM: "电流下限报警",
    SortResult.ARC_ALARM: "电弧测试报警",
    SortResult.OVERCURRENT: "过流报警",
    SortResult.BREAKDOWN: "耐压崩溃",
    SortResult.ABORTED: "测试中止",
    SortResult.R_UPPER_ALARM: "电阻上限报警",
    SortResult.R_LOWER_ALARM: "电阻下限报警",
}


@dataclass(frozen=True)
class DigitValue:
    digits: tuple[int, int, int, int]  # 0-9
    decimal_pos: int  # 0..3

    def to_float(self) -> float:
        d0, d1, d2, d3 = self.digits
        base = d0 * 1000 + d1 * 100 + d2 * 10 + d3
        if self.decimal_pos == 0:
            return float(base)
        if self.decimal_pos == 1:
            return base / 10.0
        if self.decimal_pos == 2:
            return base / 100.0
        if self.decimal_pos == 3:
            return base / 1000.0
        raise ValueError(f"invalid decimal_pos: {self.decimal_pos}")

    @staticmethod
    def from_5bytes(b: bytes) -> "DigitValue":
        if len(b) != 5:
            raise ValueError("digit value must be 5 bytes")
        digits = tuple(int(x) for x in b[:4])
        dec = int(b[4])
        if any(d < 0 or d > 9 for d in digits):
            raise ValueError(f"invalid digits: {digits}")
        if dec < 0 or dec > 3:
            raise ValueError(f"invalid decimal pos: {dec}")
        return DigitValue(digits=digits, decimal_pos=dec)


def encode_digit_value(value: float, decimal_pos: int) -> bytes:
    """
    Encode as 5 bytes: 4 digits + decimal_pos (0..3).
    The protocol examples show this is used for voltage/current/time limits etc.
    """
    if decimal_pos < 0 or decimal_pos > 3:
        raise ValueError("decimal_pos must be 0..3")
    scale = 10**decimal_pos
    raw = int(round(value * scale))
    if raw < 0 or raw > 9999:
        raise ValueError("value out of range for 4 digits (0..9999 with decimal)")
    d0 = (raw // 1000) % 10
    d1 = (raw // 100) % 10
    d2 = (raw // 10) % 10
    d3 = raw % 10
    return bytes([d0, d1, d2, d3, decimal_pos])


def build_cmd(cmd: int, data: Optional[Iterable[int]] = None) -> bytes:
    """
    PC->Device: 9 bytes total.
    AA + cmd + 6 data bytes (pad with 0) + BF
    """
    payload = list(data or [])
    if len(payload) > 6:
        raise ValueError("cmd data too long (max 6)")
    payload += [0x00] * (6 - len(payload))
    return bytes([0xAA, cmd & 0xFF, *payload, 0xBF])


def build_simple_cmd(cmd: int) -> bytes:
    return build_cmd(cmd, [])


@dataclass(frozen=True)
class MeasurementPacket:
    main1: DigitValue
    main2: DigitValue
    buffer_time: DigitValue
    sort_result: int

    @property
    def sort_text(self) -> str:
        return SORT_RESULT_TEXT.get(self.sort_result, f"未知(0x{self.sort_result:02X})")


def try_parse_measurement_frame(frame: bytes) -> Optional[MeasurementPacket]:
    """
    Device->PC: 18 bytes: AB + 15 bytes + 1 sort + AF
    
    帧格式说明:
    - 字节0: 帧头 0xAB
    - 字节1-5: 主参数1 (4位数字 + 1位小数点位置)
    - 字节6-10: 主参数2 (4位数字 + 1位小数点位置)
    - 字节11-15: 缓冲时间 (4位数字 + 1位小数点位置)
    - 字节16: 分选结果 (0x90-0x9D)
    - 字节17: 帧尾 0xAF
    """
    if len(frame) != 18:
        return None
    if frame[0] != 0xAB or frame[-1] != 0xAF:
        return None
    data15 = frame[1:16]
    sort_result = frame[16]
    try:
        main1 = DigitValue.from_5bytes(data15[0:5])
        main2 = DigitValue.from_5bytes(data15[5:10])
        buffer_time = DigitValue.from_5bytes(data15[10:15])
    except ValueError:
        return None
    return MeasurementPacket(main1=main1, main2=main2, buffer_time=buffer_time, sort_result=sort_result)


# ── 测试参数设置命令构建函数 ─────────────────────────────────────────────────────

def build_set_mode_cmd(param_kind: int) -> bytes:
    """
    设置测试参数模式 (命令: ACH)
    param_kind: 0xA0=交流耐压, 0xA1=直流耐压, 0xA2=绝缘电阻
    """
    return build_cmd(0xAC, [param_kind])


def build_set_voltage_cmd(param_kind: int, voltage: float, decimal_pos: int = 0) -> bytes:
    """
    设置输出电压 (命令: EAH)
    param_kind: 0xA0=交流耐压, 0xA1=直流耐压, 0xA2=绝缘电阻
    voltage: 电压值
    decimal_pos: 小数点位置 (0=无小数, 1=1位, 2=2位, 3=3位)
    """
    voltage_bytes = encode_digit_value(voltage, decimal_pos)
    return build_cmd(0xEA, [param_kind] + list(voltage_bytes))


def build_set_current_upper_cmd(param_kind: int, current: float, decimal_pos: int = 2) -> bytes:
    """
    设置电流上限 (命令: ECH)
    param_kind: 0xA0=交流耐压, 0xA1=直流耐压, 0xA2=绝缘电阻
    current: 电流值 (mA)
    decimal_pos: 小数点位置
    """
    current_bytes = encode_digit_value(current, decimal_pos)
    return build_cmd(0xEC, [param_kind] + list(current_bytes))


def build_set_current_lower_cmd(param_kind: int, current: float, decimal_pos: int = 2) -> bytes:
    """
    设置电流下限 (命令: EDH)
    param_kind: 0xA0=交流耐压, 0xA1=直流耐压, 0xA2=绝缘电阻
    current: 电流值 (mA)
    decimal_pos: 小数点位置
    """
    current_bytes = encode_digit_value(current, decimal_pos)
    return build_cmd(0xED, [param_kind] + list(current_bytes))


def build_set_rise_time_cmd(param_kind: int, time_s: float, decimal_pos: int = 0) -> bytes:
    """
    设置缓升时间 (命令: EFH)
    param_kind: 0xA0=交流耐压, 0xA1=直流耐压, 0xA2=绝缘电阻
    time_s: 缓升时间 (秒)
    decimal_pos: 小数点位置
    """
    time_bytes = encode_digit_value(time_s, decimal_pos)
    return build_cmd(0xEF, [param_kind] + list(time_bytes))


def build_set_test_time_cmd(param_kind: int, time_s: float, decimal_pos: int = 0) -> bytes:
    """
    设置测试时间 (命令: DAH)
    param_kind: 0xA0=交流耐压, 0xA1=直流耐压, 0xA2=绝缘电阻
    time_s: 测试时间 (秒)
    decimal_pos: 小数点位置
    """
    time_bytes = encode_digit_value(time_s, decimal_pos)
    return build_cmd(0xDA, [param_kind] + list(time_bytes))


def build_set_arc_level_cmd(param_kind: int, level: int) -> bytes:
    """
    设置电弧等级 (命令: DDH)
    param_kind: 0xA0=交流耐压, 0xA1=直流耐压, 0xA2=绝缘电阻
    level: 电弧等级 (1-9)
    """
    if level < 1 or level > 9:
        raise ValueError("arc level must be 1-9")
    return build_cmd(0xDD, [param_kind, level])


def build_set_resistance_upper_cmd(param_kind: int, resistance: float, decimal_pos: int = 0) -> bytes:
    """
    设置电阻上限 (命令: CAH) - 用于绝缘电阻测试
    param_kind: 0xA2=绝缘电阻
    resistance: 电阻值 (MΩ)
    decimal_pos: 小数点位置
    """
    resistance_bytes = encode_digit_value(resistance, decimal_pos)
    return build_cmd(0xCA, [param_kind] + list(resistance_bytes))


def build_set_resistance_lower_cmd(param_kind: int, resistance: float, decimal_pos: int = 0) -> bytes:
    """
    设置电阻下限 (命令: CBH) - 用于绝缘电阻测试
    param_kind: 0xA2=绝缘电阻
    resistance: 电阻值 (MΩ)
    decimal_pos: 小数点位置
    """
    resistance_bytes = encode_digit_value(resistance, decimal_pos)
    return build_cmd(0xCB, [param_kind] + list(resistance_bytes))


def build_set_complete_cmd() -> bytes:
    """
    设置完成，下位机刷屏 (命令: BEH)
    """
    return build_simple_cmd(0xBE)


def build_save_to_eeprom_cmd() -> bytes:
    """
    保存上位机设置数据到EEPROM (命令: E7H)
    """
    return build_simple_cmd(0xE7)

