from yd9850_protocol import build_cmd, encode_digit_value

CMD_SET_MODE = 0xAC
CMD_SET_VOLTAGE = 0xEA
CMD_SET_CURRENT = 0xEC
CMD_SET_TIME = 0xDA
CMD_CONFIRM = 0xBE

def send_test_params(self):
    # 1️⃣ 设置模式（直流耐压）
    self._serial.send(build_cmd(CMD_SET_MODE, [0xA1]))

    # 2️⃣ 电压 4000
    voltage_bytes = encode_digit_value(4000, 0)
    self._serial.send(build_cmd(CMD_SET_VOLTAGE, [0xA1, *voltage_bytes]))

    # 3️⃣ 电流 5.00
    current_bytes = encode_digit_value(5.00, 2)
    self._serial.send(build_cmd(CMD_SET_CURRENT, [0xA1, *current_bytes]))

    # 4️⃣ 时间 5秒
    time_bytes = encode_digit_value(5, 0)
    self._serial.send(build_cmd(CMD_SET_TIME, [0xA1, *time_bytes]))

    # 5️⃣ 设置完成
    self._serial.send(build_cmd(CMD_CONFIRM))

    self._append_log("参数下发完成")


if __name__ == '__main__':
    from pathlib import Path
    import sys
    from PySide6.QtWidgets import QApplication
    from ui_main import MainWindow, _apply_modern_style

    app = QApplication([])
    _apply_modern_style(app)

    if getattr(sys, "frozen", False):
        base_dir = Path(sys.executable).resolve().parent
    else:
        base_dir = Path(__file__).resolve().parent

    window = MainWindow(base_dir)
    window.show()

    app.exec()
