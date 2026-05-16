from __future__ import annotations

import collections
import csv
import json
import re
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional

import pymysql
import requests
from PySide6.QtCore import Qt, QTimer, Slot
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QFileDialog,
    QDoubleSpinBox, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QInputDialog,
    QLabel, QLineEdit, QMainWindow, QMessageBox, QPushButton,
    QSpinBox, QTableWidget, QTableWidgetItem, QTextEdit,
    QVBoxLayout, QWidget,
)
from serial.tools import list_ports

from config_io import SystemConfig, TestConfig, load_system_config, save_system_config, load_test_config, save_test_config
from serial_worker import SerialConfig, SerialController
from yd9850_protocol import (
    DigitValue, MeasurementPacket, SORT_RESULT_TEXT, SortResult, ParamKind, build_cmd,
    build_set_mode_cmd, build_set_voltage_cmd, build_set_current_upper_cmd,
    build_set_current_lower_cmd, build_set_rise_time_cmd, build_set_test_time_cmd,
    build_set_arc_level_cmd, build_set_complete_cmd, build_save_to_eeprom_cmd,
)

CMD_START    = 0xFA
CMD_RESET    = 0xFB
CMD_ACK_SORT = 0xC7

# ── MySQL 自动建表 / 写入 SQL ────────────────────────────────────────────────
_DB_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS yd9850_records (
    id           INT AUTO_INCREMENT PRIMARY KEY,
    test_time    DATETIME     NOT NULL,
    station      VARCHAR(128) DEFAULT '',
    barcode      VARCHAR(256) DEFAULT '',
    main1        DOUBLE       DEFAULT 0,
    main2        DOUBLE       DEFAULT 0,
    buffer_time  DOUBLE       DEFAULT 0,
    sort_result  VARCHAR(64)  DEFAULT '',
    is_pass      TINYINT      DEFAULT 0
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

_DB_INSERT = """
INSERT INTO yd9850_records
    (test_time, station, barcode, main1, main2, buffer_time, sort_result, is_pass)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
"""

# ── 分选结果颜色分组 ─────────────────────────────────────────────────────────
_PASS_SET = {int(SortResult.PASS_)}
_WARN_SET = {
    int(SortResult.I_UPPER_ALARM), int(SortResult.I_LOWER_ALARM),
    int(SortResult.ARC_ALARM),
    int(SortResult.R_UPPER_ALARM), int(SortResult.R_LOWER_ALARM),
}
_FAIL_SET = {
    int(SortResult.OVERCURRENT), int(SortResult.BREAKDOWN),
    int(SortResult.ABORTED),
}


def _row_bg(sort_result: int) -> Optional[QColor]:
    """根据分选结果返回行背景色。"""
    if sort_result in _PASS_SET:
        return QColor("#d4edda")   # 绿
    if sort_result in _FAIL_SET:
        return QColor("#f8d7da")   # 红
    if sort_result in _WARN_SET:
        return QColor("#fff3cd")   # 黄
    return None


def _sort_label_style(sort_result: int) -> str:
    """根据分选结果返回标签 QSS。"""
    if sort_result in _PASS_SET:
        return "QLabel { font-size: 16px; font-weight: 700; color: #1a7f37; }"
    if sort_result in _FAIL_SET:
        return "QLabel { font-size: 16px; font-weight: 700; color: #d1242f; }"
    if sort_result in _WARN_SET:
        return "QLabel { font-size: 16px; font-weight: 700; color: #b76e00; }"
    return  "QLabel { font-size: 16px; font-weight: 700; color: #555555; }"


# ── 全局主题 ─────────────────────────────────────────────────────────────────
def _apply_modern_style(app: QApplication) -> None:
    app.setStyle("Fusion")
    app.setStyleSheet("""
        QWidget { font-size: 13px; }
        QGroupBox {
            font-weight: 600; border: 1px solid #d0d7de;
            border-radius: 10px; margin-top: 10px;
        }
        QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 6px; }
        QPushButton {
            background: #1f6feb; color: white; border: 0;
            border-radius: 10px; padding: 8px 14px; font-weight: 600;
        }
        QPushButton:hover    { background: #1a60d1; }
        QPushButton:disabled { background: #9bbcf6; color: #f5f7ff; }
        QLineEdit, QComboBox, QSpinBox, QTextEdit {
            border: 1px solid #d0d7de; border-radius: 10px; padding: 6px 10px;
        }
        QTableWidget {
            border: 1px solid #d0d7de; border-radius: 10px;
            gridline-color: #e6edf3;
        }
        QHeaderView::section {
            background: #f6f8fa; padding: 6px; border: 0;
            border-bottom: 1px solid #d0d7de; font-weight: 600;
        }
    """)


# ── 辅助常量 ─────────────────────────────────────────────────────────────────
_BTN_SECONDARY = (
    "QPushButton{ background:#eaeef2; color:#111; border:1px solid #d0d7de;"
    " border-radius:10px; padding:8px 14px; }"
    "QPushButton:hover{ background:#dfe6ee; }"
    "QPushButton:disabled{ background:#f0f0f0; color:#aaa; }"
)


# ── 设置对话框 ────────────────────────────────────────────────────────────────
class SettingsDialog(QDialog):
    def __init__(
        self,
        parent: QWidget,
        ini_path: Path,
        cfg: SystemConfig,
        update_status_callback=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("设置")
        self._ini_path = ini_path
        self._cfg = cfg
        self._update_status = update_status_callback
        self.setModal(True)
        self.setMinimumSize(660, 540)

        layout = QVBoxLayout(self)

        header = QLabel("配置串口、数据库与 MES，完成后点保存，重新打开串口生效。")
        header.setStyleSheet("QLabel { font-weight: 600; color: #333; margin-bottom: 8px; }")
        layout.addWidget(header)

        content = QHBoxLayout()

        # ── 左侧：串口 + 数据库 ──────────────────────────────────────────────
        leftBox = QGroupBox("串口 + 数据库")
        leftG = QVBoxLayout(leftBox)

        serialForm = QFormLayout()
        self.portCombo = QComboBox()
        self.portCombo.setEditable(True)
        self.portCombo.addItems([f"COM{i}" for i in range(1, 33)])
        self.portCombo.setCurrentText(cfg.port_com)

        self.cmdDisplaySpin = QSpinBox()
        self.cmdDisplaySpin.setRange(0, 1)
        self.cmdDisplaySpin.setValue(int(cfg.cmd_display))

        self.uploadDbCheck = QCheckBox("上传数据库")
        self.uploadDbCheck.setChecked(bool(cfg.emrs_enable))

        serialForm.addRow("串口（COM）", self.portCombo)
        serialForm.addRow("命令显示",   self.cmdDisplaySpin)
        serialForm.addRow("数据库开关", self.uploadDbCheck)

        dbForm = QFormLayout()
        self.serverIpEdit       = QLineEdit(cfg.server_ip)
        self.serverPortSpin     = QSpinBox()
        self.serverPortSpin.setRange(1, 65535)
        self.serverPortSpin.setValue(cfg.server_port)
        self.serverUserEdit     = QLineEdit(cfg.server_user)
        self.serverPassEdit     = QLineEdit(cfg.server_pass)
        self.serverPassEdit.setEchoMode(QLineEdit.Password)
        self.serverDatabaseEdit = QLineEdit(cfg.server_database)
        self.serverStationEdit  = QLineEdit(cfg.server_station)

        dbForm.addRow("IP 地址",   self.serverIpEdit)
        dbForm.addRow("端口",      self.serverPortSpin)
        dbForm.addRow("用户名",    self.serverUserEdit)
        dbForm.addRow("密码",      self.serverPassEdit)
        dbForm.addRow("Database", self.serverDatabaseEdit)
        dbForm.addRow("工位",      self.serverStationEdit)

        leftG.addLayout(serialForm)
        leftG.addSpacing(8)
        leftG.addLayout(dbForm)

        # ── 右侧：MES ────────────────────────────────────────────────────────
        rightBox = QGroupBox("MES 设置")
        rightG = QVBoxLayout(rightBox)

        mesForm = QFormLayout()
        self.uploadMesCheck = QCheckBox("上传 MES")
        self.uploadMesCheck.setChecked(bool(cfg.data_upload_mes))
        self.postUrlEdit      = QLineEdit(cfg.post_url)

        self.barcodeRuleEdit = QTextEdit(cfg.barcode_rule)
        self.barcodeRuleEdit.setMaximumHeight(56)
        self.barcodeRuleEdit.setAcceptRichText(False)
        self.barcodeRuleEdit.setPlaceholderText("正则表达式，留空则不校验")

        self.mesPLCNumEdit       = QLineEdit(cfg.mes_plc_num)
        self.mesProduct1Edit     = QLineEdit(cfg.mes_product1)
        self.mesCustomFieldsEdit = QTextEdit(cfg.mes_custom_fields)
        self.mesCustomFieldsEdit.setMaximumHeight(80)
        self.mesCustomFieldsEdit.setAcceptRichText(False)
        self.mesCustomFieldsEdit.setPlaceholderText(
            '每行: key,value\n或 JSON: {"key": "value"}'
        )

        mesForm.addRow("MES 开关",   self.uploadMesCheck)
        mesForm.addRow("POST URL",   self.postUrlEdit)
        mesForm.addRow("设备编号",   self.mesPLCNumEdit)
        mesForm.addRow("产品型号",   self.mesProduct1Edit)
        mesForm.addRow("自定义字段", self.mesCustomFieldsEdit)
        mesForm.addRow("识别码",     self.deviceNameEdit)
        mesForm.addRow("条码规则",   self.barcodeRuleEdit)

        rightG.addLayout(mesForm)

        content.addWidget(leftBox, 2)
        content.addWidget(rightBox, 1)
        layout.addLayout(content)

        # ── 底部按钮 ─────────────────────────────────────────────────────────
        btnRow = QHBoxLayout()
        self.detectComBtn   = QPushButton("检测 COM")
        self.testSqlBtn     = QPushButton("测试 SQL 连接")
        self.testMesBtn     = QPushButton("测试 MES 上传")
        self.testBarcodeBtn = QPushButton("测试条码规则")
        self.saveBtn        = QPushButton("保存")
        self.cancelBtn      = QPushButton("取消")

        for b in (self.detectComBtn, self.testSqlBtn, self.testMesBtn,
                  self.testBarcodeBtn, self.cancelBtn):
            b.setStyleSheet(_BTN_SECONDARY)

        btnRow.addStretch(1)
        btnRow.addWidget(self.detectComBtn)
        btnRow.addWidget(self.testSqlBtn)
        btnRow.addWidget(self.testMesBtn)
        btnRow.addWidget(self.testBarcodeBtn)
        btnRow.addSpacing(10)
        btnRow.addWidget(self.saveBtn)
        btnRow.addWidget(self.cancelBtn)
        layout.addLayout(btnRow)

        self.cancelBtn.clicked.connect(self.reject)
        self.saveBtn.clicked.connect(self._on_save)
        self.testSqlBtn.clicked.connect(self._test_sql)
        self.testMesBtn.clicked.connect(self._test_mes)
        self.testBarcodeBtn.clicked.connect(self._test_barcode)
        self.detectComBtn.clicked.connect(self._detect_com_ports)

    # ── 内部工具 ─────────────────────────────────────────────────────────────
    def _toast(self, msg: str, duration: int = 2200) -> None:
        box = QMessageBox(self)
        box.setWindowTitle("提示")
        box.setText(msg)
        box.setStandardButtons(QMessageBox.NoButton)
        box.setWindowFlag(Qt.FramelessWindowHint)
        box.setStyleSheet(
            "QMessageBox { border:1px solid #1f6feb; border-radius:8px;"
            " background:rgba(30,30,30,0.85); color:#fff; padding:8px; }"
        )
        box.show()
        QTimer.singleShot(duration, box.accept)

    @Slot()
    def _detect_com_ports(self) -> None:
        ports = [p.device for p in list_ports.comports()]
        self.portCombo.clear()
        if ports:
            self.portCombo.addItems(ports)
            self.portCombo.setCurrentText(ports[0])
            self._toast(f"发现 COM 口：{', '.join(ports)}")
        else:
            self._toast("未找到串行 COM 口")

    def _test_barcode(self) -> None:
        rule = self.barcodeRuleEdit.toPlainText().strip()
        if not rule:
            QMessageBox.warning(self, "失败", "请先填写条码规则")
            return
        text, ok = QInputDialog.getText(self, "测试条码", "输入条码内容")
        if not ok or not text:
            return
        try:
            if re.compile(rule).search(text):
                self._toast("条码匹配成功 ✓")
            else:
                self._toast("条码不匹配 ✗")
        except re.error as e:
            QMessageBox.warning(self, "规则错误", f"正则表达式有误：{e}")

    def _test_sql(self) -> None:
        try:
            conn = pymysql.connect(
                host=self.serverIpEdit.text().strip(),
                port=self.serverPortSpin.value(),
                user=self.serverUserEdit.text().strip(),
                password=self.serverPassEdit.text(),
                database=self.serverDatabaseEdit.text().strip(),
                charset="utf8mb4",
                connect_timeout=5,
                cursorclass=pymysql.cursors.DictCursor,
            )
            conn.close()
            QMessageBox.information(self, "成功", "SQL 数据库连接测试成功！")
            self._toast("SQL 连接成功")
            if self._update_status:
                self._update_status("SQL 连接成功")
        except Exception as e:
            QMessageBox.warning(self, "失败", f"SQL 数据库连接失败：{e}")
            self._toast("SQL 连接失败")

    @Slot()
    def _test_mes(self) -> None:
        try:
            url = self.postUrlEdit.text().strip()
            if not url:
                QMessageBox.warning(self, "失败", "请填写 MES 上传地址")
                return

            plc_num  = self.mesPLCNumEdit.text().strip()
            product1 = self.mesProduct1Edit.text().strip()
            if not (plc_num and product1):
                QMessageBox.warning(self, "失败", "请填写设备编号和产品型号")
                return

            record: dict = {
                "PLCNum":          plc_num,
                "paramProduct1":   product1,
                "paramCode1":      "TEST_SAMPLE",
                "isOk_paramCode1": 1,
            }
            custom = self.mesCustomFieldsEdit.toPlainText().strip()
            if custom:
                if custom.startswith("{"):
                    try:
                        record.update(json.loads(custom))
                    except json.JSONDecodeError as je:
                        QMessageBox.warning(self, "失败", f"自定义字段 JSON 格式错误：{je}")
                        return
                else:
                    for line in custom.split("\n"):
                        line = line.strip()
                        if "," in line:
                            k, v = line.split(",", 1)
                            record[k.strip()] = v.strip()

            response = requests.post(
                url, json=[record], timeout=10,
                headers={"Content-Type": "application/json; charset=UTF-8"},
            )
            if response.status_code == 200:
                QMessageBox.information(self, "成功", "MES 上传测试成功！")
                self._toast("MES 上传成功")
                if self._update_status:
                    self._update_status("MES 上传成功")
            else:
                QMessageBox.warning(
                    self, "失败",
                    f"MES 上传失败：HTTP {response.status_code}\n{response.text}",
                )
                self._toast("MES 上传失败")
        except Exception as e:
            QMessageBox.warning(self, "失败", f"MES 上传异常：{e}")
            self._toast("MES 上传失败")
            if self._update_status:
                self._update_status(f"MES 上传失败: {e}")

    @Slot()
    def _on_save(self) -> None:
        self._cfg.port_com          = self.portCombo.currentText().strip() or "COM1"
        self._cfg.cmd_display       = int(self.cmdDisplaySpin.value())
        self._cfg.emrs_enable       = int(self.uploadDbCheck.isChecked())
        self._cfg.server_ip         = self.serverIpEdit.text().strip()
        self._cfg.server_port       = self.serverPortSpin.value()
        self._cfg.server_user       = self.serverUserEdit.text().strip()
        self._cfg.server_pass       = self.serverPassEdit.text().strip()
        self._cfg.server_database   = self.serverDatabaseEdit.text().strip()
        self._cfg.server_station    = self.serverStationEdit.text().strip()
        self._cfg.data_upload_mes   = int(self.uploadMesCheck.isChecked())
        self._cfg.post_url          = self.postUrlEdit.text().strip()
        self._cfg.barcode_rule      = self.barcodeRuleEdit.toPlainText().strip()
        self._cfg.mes_plc_num       = self.mesPLCNumEdit.text().strip()
        self._cfg.mes_product1      = self.mesProduct1Edit.text().strip()
        self._cfg.mes_custom_fields = self.mesCustomFieldsEdit.toPlainText().strip()
        save_system_config(self._ini_path, self._cfg)
        if self._update_status:
            self._update_status("设置已保存")
        self._toast("设置已保存")
        self.accept()


# ── 测试参数配置对话框 ────────────────────────────────────────────────────────────
class TestParamsDialog(QDialog):
    """测试参数配置对话框"""
    
    # 测试模式选项
    MODE_OPTIONS = [
        ("交流耐压", int(ParamKind.AC_WITHSTAND)),
        ("直流耐压", int(ParamKind.DC_WITHSTAND)),
        ("绝缘电阻", int(ParamKind.INSULATION)),
    ]
    
    def __init__(
        self,
        parent: QWidget,
        ini_path: Path,
        cfg: TestConfig,
        send_callback=None,
        log_callback=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("测试参数配置")
        self._ini_path = ini_path
        self._cfg = cfg
        self._send = send_callback
        self._log = log_callback
        self.setModal(True)
        self.setMinimumSize(500, 600)

        layout = QVBoxLayout(self)

        header = QLabel("配置测试参数后，点击「下发参数」将参数发送到设备。")
        header.setStyleSheet("QLabel { font-weight: 600; color: #333; margin-bottom: 8px; }")
        layout.addWidget(header)

        # ── 测试模式选择 ──────────────────────────────────────────────────────
        modeBox = QGroupBox("测试模式")
        modeLayout = QVBoxLayout(modeBox)
        
        self.modeCombo = QComboBox()
        for name, value in self.MODE_OPTIONS:
            self.modeCombo.addItem(name, value)
        # 根据当前配置设置选中项
        for i, (name, value) in enumerate(self.MODE_OPTIONS):
            if value == cfg.mode:
                self.modeCombo.setCurrentIndex(i)
                break
        
        modeLayout.addWidget(QLabel("选择测试类型："))
        modeLayout.addWidget(self.modeCombo)
        layout.addWidget(modeBox)

        # ── 电压/电阻设置 ──────────────────────────────────────────────────────
        voltageBox = QGroupBox("电压/电阻设置")
        voltageLayout = QFormLayout(voltageBox)
        
        self.voltageSpin = QDoubleSpinBox()
        self.voltageSpin.setRange(0, 9999)
        self.voltageSpin.setDecimals(1)
        self.voltageSpin.setValue(cfg.voltage1)
        self.voltageSpin.setSuffix(" V")
        
        self.voltage2Spin = QDoubleSpinBox()
        self.voltage2Spin.setRange(0, 9999)
        self.voltage2Spin.setDecimals(1)
        self.voltage2Spin.setValue(cfg.voltage2)
        self.voltage2Spin.setSuffix(" V")
        
        voltageLayout.addRow("输出电压:", self.voltageSpin)
        voltageLayout.addRow("电压下限:", self.voltage2Spin)
        layout.addWidget(voltageBox)

        # ── 电流设置 ──────────────────────────────────────────────────────────
        currentBox = QGroupBox("电流设置")
        currentLayout = QFormLayout(currentBox)
        
        self.currentUpperSpin = QDoubleSpinBox()
        self.currentUpperSpin.setRange(0, 9999)
        self.currentUpperSpin.setDecimals(3)
        self.currentUpperSpin.setValue(cfg.current)
        self.currentUpperSpin.setSuffix(" mA")
        
        self.currentLowerSpin = QDoubleSpinBox()
        self.currentLowerSpin.setRange(0, 9999)
        self.currentLowerSpin.setDecimals(3)
        self.currentLowerSpin.setValue(0)
        self.currentLowerSpin.setSuffix(" mA")
        
        currentLayout.addRow("电流上限:", self.currentUpperSpin)
        currentLayout.addRow("电流下限:", self.currentLowerSpin)
        layout.addWidget(currentBox)

        # ── 时间设置 ──────────────────────────────────────────────────────────
        timeBox = QGroupBox("时间设置")
        timeLayout = QFormLayout(timeBox)
        
        self.riseTimeSpin = QDoubleSpinBox()
        self.riseTimeSpin.setRange(0, 999)
        self.riseTimeSpin.setDecimals(1)
        self.riseTimeSpin.setValue(cfg.risetime)
        self.riseTimeSpin.setSuffix(" s")
        
        self.testTimeSpin = QDoubleSpinBox()
        self.testTimeSpin.setRange(0, 999)
        self.testTimeSpin.setDecimals(1)
        self.testTimeSpin.setValue(cfg.testtime)
        self.testTimeSpin.setSuffix(" s")
        
        timeLayout.addRow("缓升时间:", self.riseTimeSpin)
        timeLayout.addRow("测试时间:", self.testTimeSpin)
        layout.addWidget(timeBox)

        # ── 电弧等级 ──────────────────────────────────────────────────────────
        arcBox = QGroupBox("电弧设置")
        arcLayout = QFormLayout(arcBox)
        
        self.arcLevelSpin = QSpinBox()
        self.arcLevelSpin.setRange(1, 9)
        self.arcLevelSpin.setValue(5)
        
        arcLayout.addRow("电弧等级 (1-9):", self.arcLevelSpin)
        layout.addWidget(arcBox)

        # ── 底部按钮 ─────────────────────────────────────────────────────────
        btnRow = QHBoxLayout()
        self.sendBtn = QPushButton("下发参数")
        self.saveBtn = QPushButton("保存配置")
        self.cancelBtn = QPushButton("取消")
        
        self.cancelBtn.setStyleSheet(_BTN_SECONDARY)
        
        btnRow.addStretch(1)
        btnRow.addWidget(self.sendBtn)
        btnRow.addWidget(self.saveBtn)
        btnRow.addWidget(self.cancelBtn)
        layout.addLayout(btnRow)

        # 信号连接
        self.cancelBtn.clicked.connect(self.reject)
        self.saveBtn.clicked.connect(self._on_save)
        self.sendBtn.clicked.connect(self._on_send)

    def _toast(self, msg: str, duration: int = 2200) -> None:
        box = QMessageBox(self)
        box.setWindowTitle("提示")
        box.setText(msg)
        box.setStandardButtons(QMessageBox.NoButton)
        box.setWindowFlag(Qt.FramelessWindowHint)
        box.setStyleSheet(
            "QMessageBox { border:1px solid #1f6feb; border-radius:8px;"
            " background:rgba(30,30,30,0.85); color:#fff; padding:8px; }"
        )
        box.show()
        QTimer.singleShot(duration, box.accept)

    @Slot()
    def _on_save(self) -> None:
        """保存配置到文件"""
        self._cfg.mode = self.modeCombo.currentData()
        self._cfg.voltage1 = self.voltageSpin.value()
        self._cfg.voltage2 = self.voltage2Spin.value()
        self._cfg.current = self.currentUpperSpin.value()
        self._cfg.risetime = self.riseTimeSpin.value()
        self._cfg.testtime = self.testTimeSpin.value()
        save_test_config(self._ini_path, self._cfg)
        self._toast("测试参数已保存")
        if self._log:
            self._log("测试参数配置已保存")

    @Slot()
    def _on_send(self) -> None:
        """下发参数到设备"""
        if not self._send:
            QMessageBox.warning(self, "错误", "发送回调未设置")
            return
        
        mode = self.modeCombo.currentData()
        voltage = self.voltageSpin.value()
        current_upper = self.currentUpperSpin.value()
        current_lower = self.currentLowerSpin.value()
        rise_time = self.riseTimeSpin.value()
        test_time = self.testTimeSpin.value()
        arc_level = self.arcLevelSpin.value()
        
        # 构建并发送命令序列
        cmds = []
        cmd_names = []
        
        # 1. 设置测试模式
        cmds.append(build_set_mode_cmd(mode))
        cmd_names.append(f"设置模式: {self.modeCombo.currentText()}")
        
        # 2. 设置输出电压 (根据电压值确定小数点位置)
        voltage_dec = self._get_decimal_pos(voltage)
        cmds.append(build_set_voltage_cmd(mode, voltage, voltage_dec))
        cmd_names.append(f"设置电压: {voltage} V")
        
        # 3. 设置电流上限
        current_dec = self._get_decimal_pos(current_upper)
        cmds.append(build_set_current_upper_cmd(mode, current_upper, current_dec))
        cmd_names.append(f"设置电流上限: {current_upper} mA")
        
        # 4. 设置电流下限
        if current_lower > 0:
            current_lower_dec = self._get_decimal_pos(current_lower)
            cmds.append(build_set_current_lower_cmd(mode, current_lower, current_lower_dec))
            cmd_names.append(f"设置电流下限: {current_lower} mA")
        
        # 5. 设置缓升时间
        rise_dec = self._get_decimal_pos(rise_time)
        cmds.append(build_set_rise_time_cmd(mode, rise_time, rise_dec))
        cmd_names.append(f"设置缓升时间: {rise_time} s")
        
        # 6. 设置测试时间
        test_dec = self._get_decimal_pos(test_time)
        cmds.append(build_set_test_time_cmd(mode, test_time, test_dec))
        cmd_names.append(f"设置测试时间: {test_time} s")
        
        # 7. 设置电弧等级
        cmds.append(build_set_arc_level_cmd(mode, arc_level))
        cmd_names.append(f"设置电弧等级: {arc_level}")
        
        # 8. 设置完成
        cmds.append(build_set_complete_cmd())
        cmd_names.append("设置完成")
        
        # 发送所有命令
        for cmd, name in zip(cmds, cmds):
            self._send(cmd)
        
        # 记录日志
        if self._log:
            self._log("=" * 40)
            self._log("下发测试参数:")
            for name in cmd_names:
                self._log(f"  - {name}")
            self._log("=" * 40)
        
        self._toast(f"已下发 {len(cmds)} 条命令")
        self.accept()

    @staticmethod
    def _get_decimal_pos(value: float) -> int:
        """根据数值自动确定小数点位置"""
        if value >= 1000:
            return 0  # 无小数
        elif value >= 100:
            return 1  # 1位小数
        elif value >= 10:
            return 2  # 2位小数
        else:
            return 3  # 3位小数


# ── 主窗口 ────────────────────────────────────────────────────────────────────
class MainWindow(QMainWindow):
    def __init__(self, base_dir: Path) -> None:
        super().__init__()
        self.setWindowTitle("YD9850A 上位机（Python）")
        self._base_dir   = base_dir
        self._system_ini = base_dir / "systemdata.ini"
        self._sys_cfg    = load_system_config(self._system_ini)

        self._serial = SerialController()
        self._serial.connectedChanged.connect(self._on_connected_changed)
        self._serial.measurementReceived.connect(self._on_measurement)
        self._serial.log.connect(self._append_log)

        # 统计计数器
        self._counter  = 0
        self._cnt_pass = 0
        self._cnt_fail = 0
        self._cnt_warn = 0

        # 线程安全日志队列（daemon 线程 push，主线程 drain）
        self._log_queue: collections.deque[str] = collections.deque()
        self._log_timer = QTimer(self)
        self._log_timer.timeout.connect(self._drain_log_queue)
        self._log_timer.start(150)

        self._build_ui()
        self.setMinimumSize(1060, 780)

    # ── 界面构建 ──────────────────────────────────────────────────────────────
    def _build_ui(self) -> None:
        root  = QWidget()
        outer = QVBoxLayout(root)
        outer.setContentsMargins(14, 14, 14, 10)
        outer.setSpacing(10)
        self.setCentralWidget(root)

        # ── 顶部状态栏 ───────────────────────────────────────────────────────
        top = QHBoxLayout()
        self.connStatus = QLabel("未连接")
        self.connStatus.setStyleSheet("QLabel { font-weight: 700; color: #d1242f; }")
        self.portLabel = QLabel(f"端口：{self._sys_cfg.port_com}")
        top.addWidget(self.connStatus)
        top.addSpacing(12)
        top.addWidget(self.portLabel)
        top.addStretch(1)
        self.settingsBtn = QPushButton("设置")
        self.settingsBtn.setStyleSheet(_BTN_SECONDARY)
        top.addWidget(self.settingsBtn)
        outer.addLayout(top)

        # ── 条码输入行 ───────────────────────────────────────────────────────
        barcodeBox = QGroupBox("条码扫描")
        barcodeLayout = QHBoxLayout(barcodeBox)
        barcodeLayout.setContentsMargins(10, 6, 10, 6)
        self.barcodeInput = QLineEdit()
        self.barcodeInput.setPlaceholderText(
            "扫码枪扫入后自动回车触发；或手动输入后点「检验匹配」…"
        )
        self.barcodeCheckBtn = QPushButton("检验匹配")
        barcodeLayout.addWidget(QLabel("条码："))
        barcodeLayout.addWidget(self.barcodeInput)
        barcodeLayout.addWidget(self.barcodeCheckBtn)
        outer.addWidget(barcodeBox)

        # ── 控制 + 实时数值 ──────────────────────────────────────────────────
        midRow = QHBoxLayout()
        midRow.setSpacing(12)

        # 控制区
        ctrlBox = QGroupBox("控制")
        ctrlBox.setFixedWidth(230)
        cl = QVBoxLayout(ctrlBox)

        row1 = QHBoxLayout()
        self.connectBtn    = QPushButton("连接串口")
        self.disconnectBtn = QPushButton("断开")
        self.disconnectBtn.setEnabled(False)
        self.disconnectBtn.setStyleSheet(_BTN_SECONDARY)
        row1.addWidget(self.connectBtn)
        row1.addWidget(self.disconnectBtn)
        cl.addLayout(row1)

        row2 = QHBoxLayout()
        self.startBtn    = QPushButton("启动")
        self.resetBtn    = QPushButton("复位")
        self.simulateBtn = QPushButton("模拟")
        self.startBtn.setEnabled(False)
        self.resetBtn.setEnabled(False)
        row2.addWidget(self.startBtn)
        row2.addWidget(self.resetBtn)
        row2.addWidget(self.simulateBtn)
        cl.addLayout(row2)

        row3 = QHBoxLayout()
        self.testParamsBtn = QPushButton("测试参数")
        self.testParamsBtn.setStyleSheet(_BTN_SECONDARY)
        row3.addWidget(self.testParamsBtn)
        cl.addLayout(row3)

        row4 = QHBoxLayout()
        self.clearTableBtn = QPushButton("清空记录")
        self.exportCsvBtn  = QPushButton("导出 CSV")
        self.clearTableBtn.setStyleSheet(_BTN_SECONDARY)
        self.exportCsvBtn.setStyleSheet(_BTN_SECONDARY)
        row4.addWidget(self.clearTableBtn)
        row4.addWidget(self.exportCsvBtn)
        cl.addLayout(row4)
        cl.addStretch(1)

        midRow.addWidget(ctrlBox)

        # 实时数值区
        liveBox = QGroupBox("实时数值")
        lv = QGridLayout(liveBox)
        lv.setHorizontalSpacing(16)
        lv.setVerticalSpacing(8)

        bigFont = QFont()
        bigFont.setPointSize(24)
        bigFont.setBold(True)

        self.v1 = QLabel("--")
        self.v2 = QLabel("--")
        self.vt = QLabel("--")
        for lab in (self.v1, self.v2, self.vt):
            lab.setFont(bigFont)
            lab.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)

        self.sortText = QLabel("--")
        self.sortText.setStyleSheet("QLabel { font-size: 16px; font-weight: 700; color: #555; }")

        lv.addWidget(QLabel("测量值 1"), 0, 0)
        lv.addWidget(self.v1,           0, 1)
        lv.addWidget(QLabel("测量值 2"), 1, 0)
        lv.addWidget(self.v2,           1, 1)
        lv.addWidget(QLabel("缓冲时间"), 2, 0)
        lv.addWidget(self.vt,           2, 1)
        lv.addWidget(QLabel("分选结果"), 3, 0)
        lv.addWidget(self.sortText,     3, 1)
        lv.setColumnStretch(1, 1)

        midRow.addWidget(liveBox, 1)
        outer.addLayout(midRow)

        # ── 测试记录表格（6 列）────────────────────────────────────────────
        tableBox = QGroupBox("测试记录")
        tv = QVBoxLayout(tableBox)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["序", "条码", "测量值 1", "测量值 2", "缓冲时间", "分选结果"]
        )
        self.table.setColumnWidth(0, 48)   # 序号
        self.table.setColumnWidth(1, 180)  # 条码（增加宽度）
        self.table.setColumnWidth(2, 100)  # 测量值1
        self.table.setColumnWidth(3, 100)  # 测量值2
        self.table.setColumnWidth(4, 90)   # 缓冲时间
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setAlternatingRowColors(False)   # 自己控制行颜色
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        tv.addWidget(self.table)

        # 统计行
        statsRow = QHBoxLayout()
        self.statsLabel = QLabel("总计: 0  |  通过: 0  |  告警: 0  |  失败: 0  |  通过率: --")
        self.statsLabel.setStyleSheet("QLabel { font-size: 12px; color: #555; padding: 2px 0; }")
        statsRow.addWidget(self.statsLabel)
        statsRow.addStretch(1)
        tv.addLayout(statsRow)

        outer.addWidget(tableBox, 1)

        # ── 操作日志 ─────────────────────────────────────────────────────────
        logBox = QGroupBox("操作日志")
        lv2 = QVBoxLayout(logBox)
        self.logView = QTextEdit()
        self.logView.setReadOnly(True)
        self.logView.setMaximumHeight(130)
        lv2.addWidget(self.logView)
        outer.addWidget(logBox)

        # ── 底部状态条 ───────────────────────────────────────────────────────
        sbRow = QHBoxLayout()
        sbRow.addStretch(1)
        self.statusLabel = QLabel("就绪")
        self.statusLabel.setStyleSheet("QLabel { color: #666; font-size: 12px; }")
        sbRow.addWidget(self.statusLabel)
        outer.addLayout(sbRow)

        # ── 信号连接 ─────────────────────────────────────────────────────────
        self.settingsBtn.clicked.connect(self._open_settings)
        self.barcodeInput.returnPressed.connect(self._check_barcode)   # 回车触发
        self.barcodeCheckBtn.clicked.connect(self._check_barcode)
        self.connectBtn.clicked.connect(self._connect)
        self.disconnectBtn.clicked.connect(self._disconnect)
        self.startBtn.clicked.connect(self._send_start)
        self.resetBtn.clicked.connect(self._send_reset)
        self.simulateBtn.clicked.connect(self._simulate_measurement)
        self.testParamsBtn.clicked.connect(self._open_test_params)
        self.clearTableBtn.clicked.connect(self._clear_table)
        self.exportCsvBtn.clicked.connect(self._export_csv)

    # ── 通用工具 ──────────────────────────────────────────────────────────────
    def _update_status(self, message: str) -> None:
        self.statusLabel.setText(message)
        self.statusLabel.setStyleSheet(
            "QLabel { color: #1a7f37; font-size: 12px; font-weight: 600; }"
        )

    def closeEvent(self, event) -> None:  # type: ignore[override]
        try:
            self._serial.close()
        finally:
            super().closeEvent(event)

    # ── 槽函数 ────────────────────────────────────────────────────────────────
    @Slot()
    def _open_settings(self) -> None:
        dlg = SettingsDialog(self, self._system_ini, self._sys_cfg, self._update_status)
        if dlg.exec() == QDialog.Accepted:
            self._sys_cfg = load_system_config(self._system_ini)
            self.portLabel.setText(f"端口：{self._sys_cfg.port_com}")
            self._append_log("设置已更新")

    @Slot()
    def _open_test_params(self) -> None:
        """打开测试参数配置对话框"""
        test_cfg = load_test_config(self._system_ini)
        dlg = TestParamsDialog(
            self,
            self._system_ini,
            test_cfg,
            send_callback=self._serial.send,
            log_callback=self._append_log,
        )
        dlg.exec()

    @Slot()
    def _connect(self) -> None:
        cfg = SerialConfig(port=self._sys_cfg.port_com)
        self._append_log(f"正在连接 {cfg.port}…")
        self._serial.start(cfg)

    @Slot()
    def _disconnect(self) -> None:
        self._serial.stop()

    @Slot()
    def _send_start(self) -> None:
        self._serial.send(build_cmd(CMD_START))
        self._append_log("已发送：启动（FA）")

    @Slot()
    def _send_reset(self) -> None:
        self._serial.send(build_cmd(CMD_RESET))
        self._append_log("已发送：复位（FB）")

    @Slot()
    def _clear_table(self) -> None:
        self.table.setRowCount(0)
        self._counter  = 0
        self._cnt_pass = 0
        self._cnt_fail = 0
        self._cnt_warn = 0
        self._update_stats_display()
        self._append_log("已清空测试记录")

    @Slot()
    def _simulate_measurement(self) -> None:
        # 自动生成模拟条码
        import random
        sim_barcode = f"SAMPLE{random.randint(1000, 9999)}"
        self.barcodeInput.setText(sim_barcode)

        pkt = MeasurementPacket(
            main1=DigitValue(digits=(4, 0, 0, 0), decimal_pos=0),
            main2=DigitValue(digits=(0, 2, 5, 0), decimal_pos=2),
            buffer_time=DigitValue(digits=(0, 0, 0, 5), decimal_pos=0),
            sort_result=int(SortResult.PASS_),
        )
        self._append_log(f"→ 模拟测试（条码={sim_barcode}，耐压=4000 V，电流=2.50 mA，时间=5 s，结果=测试通过）")
        self._on_measurement(pkt)

    @Slot(bool, str)
    def _on_connected_changed(self, connected: bool, msg: str) -> None:
        self.connectBtn.setEnabled(not connected)
        self.disconnectBtn.setEnabled(connected)
        self.startBtn.setEnabled(connected)
        self.resetBtn.setEnabled(connected)
        if connected:
            self.connStatus.setText("已连接")
            self.connStatus.setStyleSheet("QLabel { font-weight: 700; color: #1a7f37; }")
        else:
            self.connStatus.setText("未连接")
            self.connStatus.setStyleSheet("QLabel { font-weight: 700; color: #d1242f; }")
        self._append_log(msg)

    @Slot(object)
    def _on_measurement(self, pkt_obj: object) -> None:
        if not isinstance(pkt_obj, MeasurementPacket):
            return
        pkt = pkt_obj
        v1  = pkt.main1.to_float()
        v2  = pkt.main2.to_float()
        vt  = pkt.buffer_time.to_float()
        sr  = pkt.sort_result

        # ── 实时显示 ─────────────────────────────────────────────────────
        self.v1.setText(f"{v1:g}")
        self.v2.setText(f"{v2:g}")
        self.vt.setText(f"{vt:g}")
        self.sortText.setText(pkt.sort_text)
        self.sortText.setStyleSheet(_sort_label_style(sr))

        # ── 统计 ─────────────────────────────────────────────────────────
        self._counter += 1
        if sr in _PASS_SET:
            self._cnt_pass += 1
        elif sr in _FAIL_SET:
            self._cnt_fail += 1
        elif sr in _WARN_SET:
            self._cnt_warn += 1
        self._update_stats_display()

        # ── 读取条码，写入表格后清空 ─────────────────────────────────────
        barcode = self.barcodeInput.text().strip() or "(未扫)"
        self.barcodeInput.clear()   # 测量完成后自动清空，等待下一件

        row = self.table.rowCount()
        self.table.insertRow(row)
        bg = _row_bg(sr)
        for col, text in enumerate([
            str(self._counter), barcode,
            f"{v1:g}", f"{v2:g}", f"{vt:g}",
            pkt.sort_text,
        ]):
            item = QTableWidgetItem(text)
            item.setTextAlignment(Qt.AlignCenter)
            if bg:
                item.setBackground(bg)
            self.table.setItem(row, col, item)
        self.table.scrollToBottom()

        # ── 向设备回复 ACK（C7）──────────────────────────────────────────
        self._serial.send(build_cmd(CMD_ACK_SORT))

        # ── 后台上传 ─────────────────────────────────────────────────────
        record = {
            "test_time":   datetime.now(),
            "station":     self._sys_cfg.server_station,
            "barcode":     barcode,
            "main1":       v1,
            "main2":       v2,
            "buffer_time": vt,
            "sort_result": pkt.sort_text,
            "is_pass":     1 if sr in _PASS_SET else 0,
        }
        if self._sys_cfg.emrs_enable:
            threading.Thread(
                target=self._upload_db, args=(record,), daemon=True
            ).start()
        if self._sys_cfg.data_upload_mes:
            threading.Thread(
                target=self._upload_mes, args=(record,), daemon=True
            ).start()

    @Slot()
    def _check_barcode(self) -> None:
        """条码校验：匹配则触发启动；无规则直接启动。"""
        text = self.barcodeInput.text().strip()
        if not text:
            self._append_log("⚠ 条码为空，请扫码或输入条码")
            return

        rule = self._sys_cfg.barcode_rule.strip()
        if not rule:
            # 无规则 → 直接触发测试（与 C# 版行为一致）
            self._send_start()
            return

        try:
            if re.compile(rule).search(text):
                self._append_log(f"✓ 条码匹配成功 [{text}]")
                self._send_start()
            else:
                self._append_log(f"✗ 条码不匹配 [规则: {rule}] [条码: {text}]")
                QMessageBox.warning(self, "匹配失败", f"条码不匹配规则：\n{rule}")
        except re.error as e:
            self._append_log(f"✗ 正则表达式错误：{e}")

    @Slot()
    def _export_csv(self) -> None:
        if self.table.rowCount() == 0:
            QMessageBox.information(self, "提示", "暂无记录可导出")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "导出 CSV",
            f"YD9850A_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
            "CSV 文件 (*.csv)",
        )
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                w.writerow([
                    self.table.horizontalHeaderItem(c).text()
                    for c in range(self.table.columnCount())
                ])
                for r in range(self.table.rowCount()):
                    w.writerow([
                        (self.table.item(r, c).text() if self.table.item(r, c) else "")
                        for c in range(self.table.columnCount())
                    ])
            n = self.table.rowCount()
            self._append_log(f"✓ 已导出 {n} 条记录 → {path}")
            self._update_status(f"已导出 {n} 条记录")
        except Exception as e:
            QMessageBox.warning(self, "导出失败", f"写入文件失败：{e}")

    # ── 私有辅助 ──────────────────────────────────────────────────────────────
    def _update_stats_display(self) -> None:
        n    = self._counter
        rate = f"{self._cnt_pass / n * 100:.1f}%" if n > 0 else "--"
        self.statsLabel.setText(
            f"总计: {n}  |  通过: {self._cnt_pass}  |  "
            f"告警: {self._cnt_warn}  |  失败: {self._cnt_fail}  |  通过率: {rate}"
        )

    def _append_log(self, text: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self.logView.append(f"[{ts}] {text}")

    def _drain_log_queue(self) -> None:
        """定时将后台线程推送的日志刷到 UI（线程安全）。"""
        while self._log_queue:
            self._append_log(self._log_queue.popleft())

    # ── 后台上传线程 ──────────────────────────────────────────────────────────
    def _upload_db(self, record: dict) -> None:
        """在 daemon 线程中将测量记录写入 MySQL。"""
        cfg = self._sys_cfg
        try:
            conn = pymysql.connect(
                host=cfg.server_ip,
                port=cfg.server_port,
                user=cfg.server_user,
                password=cfg.server_pass,
                database=cfg.server_database,
                charset="utf8mb4",
                connect_timeout=5,
            )
            with conn:
                with conn.cursor() as cur:
                    cur.execute(_DB_CREATE_TABLE)
                    cur.execute(
                        _DB_INSERT,
                        (
                            record["test_time"],
                            record["station"],
                            record["barcode"],
                            record["main1"],
                            record["main2"],
                            record["buffer_time"],
                            record["sort_result"],
                            record["is_pass"],
                        ),
                    )
                conn.commit()
            self._log_queue.append(f"✓ DB 上传成功 [{record['barcode']}]")
        except Exception as e:
            self._log_queue.append(f"✗ DB 上传失败 [{record['barcode']}]: {e}")

    def _upload_mes(self, record: dict) -> None:
        """在 daemon 线程中将测量记录 POST 到 MES 系统。"""
        cfg = self._sys_cfg
        url = cfg.post_url.strip()
        if not url:
            return
        try:
            # 基础必填字段（按照MES接口文档要求）
            payload: dict = {
                "PLCNum":          cfg.mes_plc_num,      # 设备编号 (追溯终端代码)
                "paramProduct1":   cfg.mes_product1,    # 产品件号
                "paramCode1":      record["barcode"],   # 序列号 (动态扫码获取)
                "isOk_paramCode1": record["is_pass"],   # 合格状态：1=合格，0=不合格
            }

            # 添加测试数据字段（作为自定义字段）
            payload["voltage"]     = record["main1"]       # 电压
            payload["current"]     = record["main2"]       # 电流
            payload["testTime"]    = record["buffer_time"] # 测试时间
            payload["testResult"]  = record["sort_result"] # 测试结果
            payload["station"]     = cfg.server_station    # 工位
            payload["testTimeStr"] = record["test_time"].strftime("%Y-%m-%d %H:%M:%S") # 测试时间字符串

            # 添加合格状态字段（按照MES接口文档格式）
            # 如果测试通过，所有测试字段都标记为合格
            if record["is_pass"] == 1:
                payload["isOk_voltage"]    = 1  # 电压合格
                payload["isOk_current"]    = 1  # 电流合格
                payload["isOk_testTime"]   = 1  # 测试时间合格
                payload["isOk_testResult"] = 1  # 测试结果合格
            else:
                # 如果测试不通过，根据具体失败类型设置相应字段为0
                payload["isOk_voltage"]    = 1
                payload["isOk_current"]    = 1
                payload["isOk_testTime"]   = 1
                payload["isOk_testResult"] = 0  # 测试结果不合格

            # 合并用户自定义字段（支持JSON格式和key,value格式）
            custom = cfg.mes_custom_fields.strip()
            if custom:
                if custom.startswith("{"):
                    # JSON格式
                    try:
                        custom_data = json.loads(custom)
                        payload.update(custom_data)
                    except json.JSONDecodeError:
                        self._log_queue.append(f"⚠ 自定义字段JSON格式错误")
                else:
                    # key,value格式（每行一个）
                    for line in custom.split("\n"):
                        line = line.strip()
                        if "," in line:
                            k, v = line.split(",", 1)
                            payload[k.strip()] = v.strip()

            # 发送到MES系统（按照接口文档要求使用数组格式）
            resp = requests.post(
                url, json=[payload], timeout=8,
                headers={"Content-Type": "application/json; charset=UTF-8"},
            )

            if resp.status_code == 200:
                self._log_queue.append(f"✓ MES 上传成功 [{record['barcode']}]")
            else:
                self._log_queue.append(
                    f"✗ MES 上传失败 [{record['barcode']}] HTTP {resp.status_code}: {resp.text[:100]}"
                )
        except Exception as e:
            self._log_queue.append(f"✗ MES 上传异常 [{record['barcode']}]: {e}")
