from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Optional

import serial
from PySide6.QtCore import QObject, QThread, Signal, Slot

from yd9850_protocol import MeasurementPacket, build_simple_cmd, try_parse_measurement_frame


@dataclass
class SerialConfig:
    port: str
    baudrate: int = 9600
    bytesize: int = 8
    parity: str = "N"
    stopbits: int = 1
    timeout_s: float = 0.1


class SerialWorker(QObject):
    connectedChanged = Signal(bool, str)  # connected, message
    measurementReceived = Signal(object)  # MeasurementPacket
    log = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self._ser: Optional[serial.Serial] = None
        self._running = False
        self._rx_buf = bytearray()

    @Slot(object)
    def start(self, cfg: SerialConfig) -> None:
        if self._running:
            return
        self._running = True
        try:
            self._ser = serial.Serial(
                port=cfg.port,
                baudrate=cfg.baudrate,
                bytesize=cfg.bytesize,
                parity=cfg.parity,
                stopbits=cfg.stopbits,
                timeout=cfg.timeout_s,
            )
            self.connectedChanged.emit(True, f"已连接 {cfg.port} @ {cfg.baudrate}")
            self.log.emit(f"串口打开成功：{cfg.port}")
        except Exception as e:
            self._ser = None
            self._running = False
            self.connectedChanged.emit(False, f"连接失败：{e}")
            self.log.emit(f"串口打开失败：{e}")
            return

        while self._running:
            try:
                if not self._ser:
                    break
                chunk = self._ser.read(256)
                if chunk:
                    self.log.emit(f"[串口接收] {len(chunk)} 字节: {chunk.hex().upper()}")
                    self._rx_buf.extend(chunk)
                    self._drain_frames()
                else:
                    time.sleep(0.01)
            except Exception as e:
                import traceback
                self.log.emit(f"[串口读异常] {e}\n{traceback.format_exc()}")
                break

        try:
            if self._ser and self._ser.is_open:
                self._ser.close()
        except Exception:
            pass
        self._ser = None
        self._running = False
        self.connectedChanged.emit(False, "已断开")

    @Slot()
    def stop(self) -> None:
        self._running = False

    @Slot(bytes)
    def write_bytes(self, data: bytes) -> None:
        if not self._ser or not self._ser.is_open:
            self.log.emit("串口未连接，发送失败")
            return
        try:
            self._ser.write(data)
        except Exception as e:
            self.log.emit(f"串口发送异常：{e}")

    def _drain_frames(self) -> None:
        # Frame is fixed length 18: AB ... AF
        while True:
            # 查找帧头 0xAB
            start = self._rx_buf.find(b"\xAB")
            if start < 0:
                # 没有找到帧头，记录原始数据便于调试
                if len(self._rx_buf) > 0:
                    self.log.emit(f"[调试] 缓存中无帧头(0xAB)，原始数据: {self._rx_buf.hex().upper()}")
                # keep buffer small
                if len(self._rx_buf) > 4096:
                    self.log.emit(f"[警告] 接收缓存过大(>4KB)，已清理。当前缓存大小: {len(self._rx_buf)}")
                    self._rx_buf = self._rx_buf[-256:]
                return
            if start > 0:
                self.log.emit(f"[调试] 跳过帧头前的无效字节: {self._rx_buf[:start].hex().upper()}")
                del self._rx_buf[:start]
            
            # 检查是否有足够的数据
            if len(self._rx_buf) < 18:
                self.log.emit(f"[调试] 缓存不足(需18字节，现有{len(self._rx_buf)}字节): {self._rx_buf.hex().upper()}")
                return
            
            # 提取18字节帧
            frame = bytes(self._rx_buf[:18])
            del self._rx_buf[:18]
            
            # 详细记录帧内容
            self.log.emit(f"[接收] 完整数据帧(18字节): {frame.hex().upper()}")
            self.log.emit(f"  - 帧头: {frame[0]:02X} (期望: AB)")
            self.log.emit(f"  - 主参数1: {frame[1:6].hex().upper()}")
            self.log.emit(f"  - 主参数2: {frame[6:11].hex().upper()}")
            self.log.emit(f"  - 缓冲时间: {frame[11:16].hex().upper()}")
            self.log.emit(f"  - 分选结果: {frame[16]:02X}")
            self.log.emit(f"  - 帧尾: {frame[17]:02X} (期望: AF)")
            
            # 解析帧
            pkt = try_parse_measurement_frame(frame)
            if pkt:
                self.log.emit(f"[成功] 数据解析成功!")
                self.log.emit(f"  - 主参数1 = {pkt.main1.to_float()}")
                self.log.emit(f"  - 主参数2 = {pkt.main2.to_float()}")
                self.log.emit(f"  - 缓冲时间 = {pkt.buffer_time.to_float()}")
                self.log.emit(f"  - 分选结果 = {pkt.sort_text}")
                self.measurementReceived.emit(pkt)
            else:
                self.log.emit(f"[失败] 数据帧解析失败，请检查帧格式!")
                # 帧尾不是AF时，尝试继续查找下一个帧头
                if frame[17] != 0xAF:
                    self.log.emit(f"[警告] 帧尾错误(期望AF，实际{frame[17]:02X})，尝试恢复...")


class SerialController(QObject):
    connectedChanged = Signal(bool, str)
    measurementReceived = Signal(object)
    log = Signal(str)

    _startRequested = Signal(object)  # SerialConfig
    _stopRequested = Signal()
    _writeRequested = Signal(bytes)

    def __init__(self) -> None:
        super().__init__()
        self._thread = QThread()
        self._worker = SerialWorker()
        self._worker.moveToThread(self._thread)
        self._thread.finished.connect(self._worker.deleteLater)

        self._worker.connectedChanged.connect(self.connectedChanged)
        self._worker.measurementReceived.connect(self.measurementReceived)
        self._worker.log.connect(self.log)

        self._startRequested.connect(self._worker.start)
        self._stopRequested.connect(self._worker.stop)
        self._writeRequested.connect(self._worker.write_bytes)

        self._thread.start()

    def start(self, cfg: SerialConfig) -> None:
        self._startRequested.emit(cfg)

    def stop(self) -> None:
        self._stopRequested.emit()

    def send(self, data: bytes) -> None:
        self._writeRequested.emit(data)

    def close(self) -> None:
        self.stop()
        self._thread.quit()
        self._thread.wait(1500)

