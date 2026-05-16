# YD9850A 上位机（Python / Win10）

## 功能
- 串口：`9600,n,8,1`，按 YD9850 协议发送命令/接收测量数据包
- UI：显示解析后的测量值（主参数1/主参数2/缓冲时间）和分选结果
- 配置：可读取/保存 `systemdata.ini`（串口号等）与 `conf.ini`（测试参数）

## 安装

```bash
python -m venv .venv
.venv\\Scripts\\activate
pip install -r requirements.txt
```

## 运行

```bash
python main.py
```

## 协议要点
- PC->设备：固定 9 字节：`AA` + 命令 + 数据(可选，填 0 补齐) + `BF`
- 设备->PC：固定 18 字节：`AB` + 15 字节测量数据 + 1 字节分选结果 + `AF`

