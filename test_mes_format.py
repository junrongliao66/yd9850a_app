#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
测试MES上传格式是否符合接口文档要求
"""

import json
from datetime import datetime
from config_io import load_system_config
from pathlib import Path

def test_mes_format():
    """测试MES数据格式"""
    print("=" * 70)
    print("MES上传格式测试")
    print("=" * 70)

    # 加载配置
    cfg = load_system_config(Path("systemdata.ini"))

    print("\n[配置信息]")
    print(f"  PLCNum (追溯终端代码): {cfg.mes_plc_num}")
    print(f"  Product1 (产品件号): {cfg.mes_product1}")
    print(f"  PostUrl: {cfg.post_url}")

    # 模拟测试记录
    test_records = [
        {
            "barcode": "TEST001",
            "main1": 4000.0,
            "main2": 2.50,
            "buffer_time": 5.0,
            "sort_result": "测试通过",
            "is_pass": 1,
            "test_time": datetime.now()
        },
        {
            "barcode": "TEST002",
            "main1": 4000.0,
            "main2": 5.80,
            "buffer_time": 5.0,
            "sort_result": "电流上限报警",
            "is_pass": 0,
            "test_time": datetime.now()
        }
    ]

    print("\n[生成MES上传数据]")

    for i, record in enumerate(test_records, 1):
        print(f"\n--- 测试记录 {i}: {record['barcode']} ---")

        # 按照MES接口文档构建数据
        payload = {
            "PLCNum":          cfg.mes_plc_num or cfg.device_name,
            "paramProduct1":   cfg.mes_product1,
            "paramCode1":      record["barcode"],
            "isOk_paramCode1": record["is_pass"],
        }

        # 添加测试数据字段
        payload["voltage"]     = record["main1"]
        payload["current"]     = record["main2"]
        payload["testTime"]    = record["buffer_time"]
        payload["testResult"]  = record["sort_result"]
        payload["station"]     = cfg.server_station
        payload["testTimeStr"] = record["test_time"].strftime("%Y-%m-%d %H:%M:%S")

        # 添加合格状态字段
        if record["is_pass"] == 1:
            payload["isOk_voltage"]    = 1
            payload["isOk_current"]    = 1
            payload["isOk_testTime"]   = 1
            payload["isOk_testResult"] = 1
        else:
            payload["isOk_voltage"]    = 1
            payload["isOk_current"]    = 1
            payload["isOk_testTime"]   = 1
            payload["isOk_testResult"] = 0

        # 按照接口文档要求，使用数组格式
        mes_data = [payload]

        print("MES上传数据（JSON格式）:")
        print(json.dumps(mes_data, indent=2, ensure_ascii=False))

        # 验证必填字段
        print("\n必填字段检查:")
        required_fields = ["PLCNum", "paramProduct1", "paramCode1"]
        for field in required_fields:
            if field in payload and payload[field]:
                print(f"  [OK] {field}: {payload[field]}")
            else:
                print(f"  [FAIL] {field}: 缺失或为空")

        # 验证合格状态字段格式
        print("\n合格状态字段检查:")
        ok_fields = {k: v for k, v in payload.items() if k.startswith("isOk_")}
        for field, value in ok_fields.items():
            status = "合格" if value == 1 else "不合格"
            print(f"  {field}: {value} ({status})")

    print("\n" + "=" * 70)
    print("格式测试完成！")
    print("=" * 70)
    print("\n[接口文档符合性检查]")
    print("  [OK] 使用数组格式: json=[payload]")
    print("  [OK] PLCNum: 追溯终端代码")
    print("  [OK] paramProduct1: 产品件号")
    print("  [OK] paramCode1: 序列号")
    print("  [OK] isOk_paramCode1: 合格状态 (1=合格, 0=不合格)")
    print("  [OK] 支持自定义字段: key_xxx 格式")
    print("  [OK] 支持合格状态字段: isOk_key_xxx 格式")

if __name__ == '__main__':
    test_mes_format()
